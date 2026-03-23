"""
Enterprise Value Provider — fetches real EV data with a 4-tier fallback chain.

Tier 1: yfinance live fetch        (public companies with market data)
Tier 2: CS1 revenue-based estimate (any company in your CS1 database)
Tier 3: Hardcoded dict             (known tickers, avoids repeat failures)
Tier 4: DEFAULT_EV_MM = 100.0      (universal last resort)
"""
from __future__ import annotations

import asyncio
from typing import Dict, List, Optional
import structlog

try:
    import yfinance as yf
except ImportError:
    yf = None  # yfinance optional — falls back gracefully to lower tiers

logger = structlog.get_logger()

DEFAULT_EV_MM = 100.0  # $100M fallback when no data available

# Hardcoded EVs for common tickers (in $M) — used when yfinance is unavailable
FALLBACK_EVS: Dict[str, float] = {
    "NVDA":  2_200_000.0,
    "WMT":     600_000.0,
    "JPM":     550_000.0,
    "GE":       90_000.0,
    "DG":       20_000.0,
    "MSFT":  3_000_000.0,
    "AMZN":  1_800_000.0,
    "GOOGL": 2_100_000.0,
    "META":  1_200_000.0,
    "TSLA":    700_000.0,
}

# Revenue multiples by sector — used to estimate EV from CS1 revenue_mm
# EV ≈ revenue_mm × sector_multiple
SECTOR_EV_MULTIPLES: Dict[str, float] = {
    "technology":           8.0,
    "healthcare":           5.0,
    "financial_services":   4.0,
    "manufacturing":        2.5,
    "retail":               1.5,
    "energy":               2.0,
    "industrials":          2.5,
    "services":             3.0,
    "professional_services":3.5,
}
DEFAULT_MULTIPLE = 3.0  # fallback multiple for unknown sectors


class EnterpriseValueProvider:
    """
    Fetches enterprise values for a list of tickers.

    For each ticker the resolution order is:
      1. In-memory cache (avoid repeat network calls)
      2. yfinance live fetch (public companies)
      3. CS1 revenue × sector multiple (private or unlisted companies)
      4. Hardcoded FALLBACK_EVS dict
      5. DEFAULT_EV_MM = $100M

    Usage:
        provider = EnterpriseValueProvider(cs1_client)
        ev_map = await provider.get_enterprise_values(views)
        # {"company_id_1": 2_200_000.0, "company_id_2": 450_000.0, ...}
    """

    def __init__(self, cs1_client=None):
        """
        Args:
            cs1_client: Optional CS1Client instance. When provided, enables
                        Tier 2 (revenue-based EV estimation for private companies).
        """
        self._cs1 = cs1_client
        self._cache: Dict[str, float] = {}   # keyed by ticker

    async def get_enterprise_values(
        self,
        views,  # List[PortfolioCompanyView]
    ) -> Dict[str, float]:
        """
        Fetch EV for each company view.
        Returns dict mapping company_id → EV in $M.
        """
        result: Dict[str, float] = {}
        to_fetch = []

        for view in views:
            ticker = view.ticker.upper()
            if ticker in self._cache:
                result[view.company_id] = self._cache[ticker]
            else:
                to_fetch.append(view)

        if to_fetch:
            tasks = [self._resolve_ev(v) for v in to_fetch]
            resolved = await asyncio.gather(*tasks, return_exceptions=True)

            for view, ev in zip(to_fetch, resolved):
                if isinstance(ev, Exception):
                    logger.warning("ev_resolution_failed",
                                   ticker=view.ticker, error=str(ev))
                    ev = DEFAULT_EV_MM
                self._cache[view.ticker.upper()] = ev
                result[view.company_id] = ev

        return result

    # ── private resolution chain ──────────────────────────────────────

    async def _resolve_ev(self, view) -> float:
        """Try each tier in order, return first value > 0."""
        ticker = view.ticker.upper()

        # Tier 1 — yfinance (public companies)
        ev = await self._from_yfinance(ticker)
        if ev:
            logger.info("ev_source_yfinance", ticker=ticker, ev_mm=round(ev, 1))
            return ev

        # Tier 2 — CS1 revenue-based estimate (private companies)
        ev = await self._from_cs1_revenue(view)
        if ev:
            logger.info("ev_source_cs1_revenue", ticker=ticker, ev_mm=round(ev, 1))
            return ev

        # Tier 3 — hardcoded fallback dict
        if ticker in FALLBACK_EVS:
            logger.info("ev_source_hardcoded", ticker=ticker)
            return FALLBACK_EVS[ticker]

        # Tier 4 — universal default
        logger.warning("ev_source_default", ticker=ticker, ev_mm=DEFAULT_EV_MM)
        return DEFAULT_EV_MM

    async def _from_yfinance(self, ticker: str) -> Optional[float]:
        """
        Fetch EV from yfinance in a thread pool (blocking call).
        Returns None if ticker is unknown, private, or fetch fails.
        """
        loop = asyncio.get_event_loop()
        try:
            ev = await loop.run_in_executor(None, self._yfinance_ev, ticker)
            return ev if ev and ev > 0 else None
        except Exception as exc:
            logger.debug("yfinance_miss", ticker=ticker, reason=str(exc))
            return None

    async def _from_cs1_revenue(self, view) -> Optional[float]:
        """
        Estimate EV from CS1 revenue data using sector revenue multiples.
        Formula: EV ≈ revenue_mm × sector_multiple

        This is the key tier for NEW or PRIVATE companies — any company
        in CS1 with revenue data will get a meaningful EV estimate here
        rather than falling all the way to the $100M default.
        """
        if self._cs1 is None:
            return None

        try:
            company = await self._cs1.get_company_by_ticker(view.ticker)
            if not company or not company.revenue_mm or company.revenue_mm <= 0:
                return None

            multiple = SECTOR_EV_MULTIPLES.get(view.sector, DEFAULT_MULTIPLE)
            ev = company.revenue_mm * multiple

            logger.info(
                "ev_estimated_from_revenue",
                ticker=view.ticker,
                revenue_mm=company.revenue_mm,
                sector=view.sector,
                multiple=multiple,
                ev_mm=round(ev, 1),
            )
            return ev

        except Exception as exc:
            logger.warning("cs1_revenue_fetch_failed",
                           ticker=view.ticker, error=str(exc))
            return None

    @staticmethod
    def _yfinance_ev(ticker: str) -> Optional[float]:
        """
        Blocking yfinance call — always run inside run_in_executor.
        EV = market_cap + total_debt - cash, converted to $M.
        """
        if yf is None:
            return None

        info = yf.Ticker(ticker).info

        # yfinance often returns this directly
        ev_direct = info.get("enterpriseValue")
        if ev_direct and ev_direct > 0:
            return ev_direct / 1_000_000

        # Manual calculation
        market_cap = info.get("marketCap", 0) or 0
        total_debt = info.get("totalDebt", 0) or 0
        cash       = info.get("totalCash", 0) or 0

        if market_cap == 0:
            return None  # private company or bad data — let next tier handle it

        ev = (market_cap + total_debt - cash) / 1_000_000
        return max(ev, 1.0)


# Module-level singleton (no CS1 client — injected at runtime if needed)
ev_provider = EnterpriseValueProvider()