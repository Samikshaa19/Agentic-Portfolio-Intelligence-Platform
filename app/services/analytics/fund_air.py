"""Fund-AI-R Calculator - Portfolio-level AI-readiness aggregation."""
from dataclasses import dataclass, field
from typing import List, Dict, Optional
import structlog

from app.services.integration.portfolio_data_service import PortfolioCompanyView

logger = structlog.get_logger()

# Sector benchmarks for quartile calculation
SECTOR_BENCHMARKS = {
    "technology":          {"q1": 75, "q2": 65, "q3": 55, "q4": 45},
    "healthcare":          {"q1": 70, "q2": 58, "q3": 48, "q4": 38},
    "financial_services":  {"q1": 72, "q2": 60, "q3": 50, "q4": 40},
    "manufacturing":       {"q1": 68, "q2": 55, "q3": 45, "q4": 35},
    "retail":              {"q1": 65, "q2": 52, "q3": 42, "q4": 32},
    "energy":              {"q1": 60, "q2": 48, "q3": 38, "q4": 28},
}

# Default benchmark used when a company's sector is not in SECTOR_BENCHMARKS
DEFAULT_BENCHMARK = {"q1": 70, "q2": 58, "q3": 48, "q4": 38}

# Default enterprise value (in $M) used when a company has no EV provided
DEFAULT_EV_MM = 100.0


@dataclass
class FundMetrics:
    """Fund-level AI-readiness metrics."""
    fund_id: str
    fund_air: float                     # EV-weighted average Org-AI-R
    company_count: int
    quartile_distribution: Dict[int, int]  # {1: n, 2: n, 3: n, 4: n}
    sector_hhi: float                   # Herfindahl-Hirschman Index (sector concentration)
    avg_delta_since_entry: float
    total_ev_mm: float
    ai_leaders_count: int               # Score >= 70
    ai_laggards_count: int              # Score < 50

    # Derived convenience fields (computed post-init)
    top_quartile_pct: float = field(init=False)
    bottom_quartile_pct: float = field(init=False)

    def __post_init__(self):
        total = self.company_count or 1
        self.top_quartile_pct = round(self.quartile_distribution.get(1, 0) / total * 100, 1)
        self.bottom_quartile_pct = round(self.quartile_distribution.get(4, 0) / total * 100, 1)

    def to_dict(self) -> dict:
        return {
            "fund_id": self.fund_id,
            "fund_air": self.fund_air,
            "company_count": self.company_count,
            "quartile_distribution": self.quartile_distribution,
            "top_quartile_pct": self.top_quartile_pct,
            "bottom_quartile_pct": self.bottom_quartile_pct,
            "sector_hhi": self.sector_hhi,
            "avg_delta_since_entry": self.avg_delta_since_entry,
            "total_ev_mm": self.total_ev_mm,
            "ai_leaders_count": self.ai_leaders_count,
            "ai_laggards_count": self.ai_laggards_count,
        }


class FundAIRCalculator:
    """Calculates Fund-AI-R using EV-weighted aggregation."""

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def calculate_fund_metrics(
        self,
        fund_id: str,
        companies: List[PortfolioCompanyView],
        enterprise_values: Optional[Dict[str, float]] = None,
    ) -> FundMetrics:
        """
        Compute Fund-AI-R and portfolio-level metrics.

        Args:
            fund_id:           Identifier for the fund (e.g. "growth_fund_v").
            companies:         List of PortfolioCompanyView objects from CS1-CS4.
            enterprise_values: Optional dict mapping company_id -> EV in $M.
                               Missing companies default to DEFAULT_EV_MM.

        Returns:
            FundMetrics dataclass with all aggregated metrics.

        Raises:
            ValueError: If companies list is empty.
        """
        if not companies:
            raise ValueError("Cannot calculate Fund-AI-R for empty portfolio")

        ev_map = enterprise_values or {}

        # ── 1. EV-weighted Org-AI-R ──────────────────────────────────── #
        total_ev = sum(ev_map.get(c.company_id, DEFAULT_EV_MM) for c in companies)
        weighted_sum = sum(
            ev_map.get(c.company_id, DEFAULT_EV_MM) * c.org_air
            for c in companies
        )
        fund_air = weighted_sum / total_ev if total_ev > 0 else 0.0

        # ── 2. Quartile distribution ─────────────────────────────────── #
        quartile_dist: Dict[int, int] = {1: 0, 2: 0, 3: 0, 4: 0}
        for c in companies:
            q = self._get_quartile(c.org_air, c.sector)
            quartile_dist[q] += 1

        # ── 3. Sector HHI (concentration risk) ──────────────────────── #
        sector_ev: Dict[str, float] = {}
        for c in companies:
            ev = ev_map.get(c.company_id, DEFAULT_EV_MM)
            sector_ev[c.sector] = sector_ev.get(c.sector, 0.0) + ev
        hhi = (
            sum((ev / total_ev) ** 2 for ev in sector_ev.values())
            if total_ev > 0
            else 0.0
        )

        # ── 4. Avg delta since entry ─────────────────────────────────── #
        avg_delta = sum(c.delta_since_entry for c in companies) / len(companies)

        # ── 5. Leaders / laggards ────────────────────────────────────── #
        ai_leaders = sum(1 for c in companies if c.org_air >= 70)
        ai_laggards = sum(1 for c in companies if c.org_air < 50)

        metrics = FundMetrics(
            fund_id=fund_id,
            fund_air=round(fund_air, 1),
            company_count=len(companies),
            quartile_distribution=quartile_dist,
            sector_hhi=round(hhi, 4),
            avg_delta_since_entry=round(avg_delta, 1),
            total_ev_mm=round(total_ev, 1),
            ai_leaders_count=ai_leaders,
            ai_laggards_count=ai_laggards,
        )

        logger.info(
            "fund_air_calculated",
            fund_id=fund_id,
            fund_air=metrics.fund_air,
            company_count=metrics.company_count,
            sector_hhi=metrics.sector_hhi,
        )
        return metrics

    # ------------------------------------------------------------------ #
    #  Private helpers                                                     #
    # ------------------------------------------------------------------ #

    def _get_quartile(self, score: float, sector: str) -> int:
        """
        Map an Org-AI-R score to sector-relative quartile (1 = best, 4 = worst).

        Uses SECTOR_BENCHMARKS; falls back to DEFAULT_BENCHMARK for unknown sectors.
        """
        # Normalise sector string — strip spaces, lowercase, replace spaces with _
        normalised = sector.strip().lower().replace(" ", "_")
        benchmarks = SECTOR_BENCHMARKS.get(normalised, DEFAULT_BENCHMARK)

        if score >= benchmarks["q1"]:
            return 1
        elif score >= benchmarks["q2"]:
            return 2
        elif score >= benchmarks["q3"]:
            return 3
        else:
            return 4


# Module-level singleton
fund_air_calculator = FundAIRCalculator()