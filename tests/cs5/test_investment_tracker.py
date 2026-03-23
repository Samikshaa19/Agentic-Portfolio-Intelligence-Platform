"""
tests/cs5/test_investment_tracker.py

Unit tests for the Investment Tracker with ROI bonus task.

Run with:
    pytest tests/cs5/test_investment_tracker.py -v

Tests verify:
  1. InvestmentTracker is importable and instantiable
  2. CompanyROI dataclass has correct fields
  3. FundROISummary aggregation is correct
  4. EBITDA model matches v2.0 parameters
  5. EV uplift and MOIC calculations are correct
  6. Status classification (on_track / watch / at_risk) is correct
  7. InvestmentTracker calls CS1-CS4 (not hardcoded data)
  8. get_investment_tracker() returns a singleton
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, Optional, Tuple


# ── Stubs ──────────────────────────────────────────────────────────────────────

@dataclass
class MockCompanyView:
    """Minimal PortfolioCompanyView stub."""
    company_id: str
    ticker: str
    name: str
    sector: str
    org_air: float
    vr_score: float
    hr_score: float
    synergy_score: float
    confidence_interval: Tuple[float, float]
    entry_org_air: float
    delta_since_entry: float
    evidence_count: int
    last_updated: datetime = None

    def __post_init__(self):
        if self.last_updated is None:
            self.last_updated = datetime.now(timezone.utc)


def make_nvda_view() -> MockCompanyView:
    return MockCompanyView(
        company_id="uuid-nvda",
        ticker="NVDA",
        name="NVIDIA Corporation",
        sector="technology",
        org_air=78.5,
        vr_score=82.0,
        hr_score=75.0,
        synergy_score=6.5,
        confidence_interval=(68.0, 89.0),
        entry_org_air=65.0,
        delta_since_entry=13.5,
        evidence_count=42,
    )


def make_jpm_view() -> MockCompanyView:
    return MockCompanyView(
        company_id="uuid-jpm",
        ticker="JPM",
        name="JPMorgan Chase",
        sector="financial_services",
        org_air=55.0,
        vr_score=58.0,
        hr_score=60.0,
        synergy_score=4.0,
        confidence_interval=(45.0, 65.0),
        entry_org_air=55.0,
        delta_since_entry=0.0,
        evidence_count=28,
    )


def make_ge_view() -> MockCompanyView:
    """At-risk company — low score, declining."""
    return MockCompanyView(
        company_id="uuid-ge",
        ticker="GE",
        name="GE Aerospace",
        sector="manufacturing",
        org_air=35.0,
        vr_score=38.0,
        hr_score=40.0,
        synergy_score=2.0,
        confidence_interval=(25.0, 45.0),
        entry_org_air=42.0,
        delta_since_entry=-7.0,
        evidence_count=15,
    )


# ── Fixtures ───────────────────────────────────────────────────────────────────

@pytest.fixture
def nvda_view():
    return make_nvda_view()


@pytest.fixture
def three_views():
    return [make_nvda_view(), make_jpm_view(), make_ge_view()]


@pytest.fixture
def mock_portfolio_service(nvda_view):
    svc = MagicMock()
    svc.get_company_view = AsyncMock(return_value=nvda_view)
    svc.get_portfolio_view = AsyncMock(return_value=[nvda_view])
    return svc


@pytest.fixture
def mock_ev_provider():
    provider = MagicMock()
    provider.get_enterprise_values = AsyncMock(
        return_value={"uuid-nvda": 2_200_000.0}
    )
    return provider


# ── 1. Import and instantiation ────────────────────────────────────────────────

def test_investment_tracker_importable():
    """InvestmentTracker can be imported."""
    from investment_tracker.investment_tracker import InvestmentTracker
    assert InvestmentTracker is not None


def test_company_roi_importable():
    """CompanyROI dataclass is importable."""
    from investment_tracker.investment_tracker import CompanyROI
    assert CompanyROI is not None


def test_fund_roi_summary_importable():
    """FundROISummary dataclass is importable."""
    from investment_tracker.investment_tracker import FundROISummary
    assert FundROISummary is not None


def test_get_investment_tracker_returns_instance():
    """get_investment_tracker() returns an InvestmentTracker."""
    from investment_tracker.investment_tracker import get_investment_tracker, InvestmentTracker
    tracker = get_investment_tracker()
    assert isinstance(tracker, InvestmentTracker)


def test_get_investment_tracker_singleton():
    """get_investment_tracker() returns the same instance each call."""
    from investment_tracker.investment_tracker import get_investment_tracker
    t1 = get_investment_tracker()
    t2 = get_investment_tracker()
    assert t1 is t2


# ── 2. CompanyROI field validation ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_company_roi_has_required_fields(mock_portfolio_service, mock_ev_provider):
    """CompanyROI returned by get_company_roi() has all expected fields."""
    from investment_tracker.investment_tracker import InvestmentTracker, CompanyROI

    tracker = InvestmentTracker(portfolio_service=mock_portfolio_service)
    tracker._ev_provider = mock_ev_provider

    roi = await tracker.get_company_roi("NVDA")

    assert isinstance(roi, CompanyROI)
    assert roi.ticker == "NVDA"
    assert roi.company_id == "uuid-nvda"

    # Score fields
    assert roi.entry_org_air == 65.0
    assert roi.current_org_air == 78.5
    assert roi.delta_org_air == pytest.approx(13.5, abs=0.1)

    # EV fields must be present
    assert roi.entry_ev_mm > 0
    assert roi.current_ev_mm == pytest.approx(2_200_000.0, rel=0.01)
    assert isinstance(roi.ev_uplift_mm, float)
    assert isinstance(roi.ev_uplift_pct, float)

    # Return metrics
    assert roi.moic > 0
    assert isinstance(roi.irr_est_pct, float)

    # Status
    assert roi.status in ("on_track", "watch", "at_risk")

    # EBITDA scenarios
    assert roi.ebitda is not None
    assert isinstance(roi.ebitda.base_pct, float)
    assert isinstance(roi.ebitda.conservative_pct, float)
    assert isinstance(roi.ebitda.optimistic_pct, float)
    assert isinstance(roi.ebitda.risk_adjusted_pct, float)


# ── 3. EBITDA model accuracy ───────────────────────────────────────────────────

def test_ebitda_model_conservative_is_70_pct_of_base():
    """Conservative scenario = 70% of base."""
    from investment_tracker.investment_tracker import InvestmentTracker
    tracker = InvestmentTracker.__new__(InvestmentTracker)
    tracker._holding_years = 3.0

    ebitda = tracker._project_ebitda(
        entry_score=65.0, current_score=78.5, hr_score=75.0
    )
    assert ebitda.conservative_pct == pytest.approx(ebitda.base_pct * 0.70, abs=0.01)


def test_ebitda_model_optimistic_is_130_pct_of_base():
    """Optimistic scenario = 130% of base."""
    from investment_tracker.investment_tracker import InvestmentTracker
    tracker = InvestmentTracker.__new__(InvestmentTracker)
    tracker._holding_years = 3.0

    ebitda = tracker._project_ebitda(
        entry_score=65.0, current_score=78.5, hr_score=75.0
    )
    assert ebitda.optimistic_pct == pytest.approx(ebitda.base_pct * 1.30, abs=0.01)


def test_ebitda_delta_air_computed_correctly():
    """delta_air = current_score - entry_score."""
    from investment_tracker.investment_tracker import InvestmentTracker
    tracker = InvestmentTracker.__new__(InvestmentTracker)
    tracker._holding_years = 3.0

    ebitda = tracker._project_ebitda(
        entry_score=60.0, current_score=75.0, hr_score=70.0
    )
    assert ebitda.delta_air == pytest.approx(15.0, abs=0.1)


def test_ebitda_no_improvement_gives_near_zero_base():
    """Zero score improvement → near-zero EBITDA impact."""
    from investment_tracker.investment_tracker import InvestmentTracker
    tracker = InvestmentTracker.__new__(InvestmentTracker)
    tracker._holding_years = 3.0

    ebitda = tracker._project_ebitda(
        entry_score=65.0, current_score=65.0, hr_score=70.0
    )
    assert abs(ebitda.base_pct) < 1.0  # near zero


# ── 4. EV uplift and MOIC ─────────────────────────────────────────────────────

def test_moic_greater_than_one_when_score_improves():
    """Positive score delta → MOIC > 1."""
    from investment_tracker.investment_tracker import InvestmentTracker
    tracker = InvestmentTracker.__new__(InvestmentTracker)
    tracker._holding_years = 3.0
    tracker._ev_provider = MagicMock()
    tracker._fund_calc = MagicMock()

    roi = tracker._build_company_roi(make_nvda_view(), current_ev_mm=2_200_000.0)
    assert roi.moic > 1.0


def test_ev_uplift_positive_when_score_improves():
    """Positive score delta → positive EV uplift."""
    from investment_tracker.investment_tracker import InvestmentTracker
    tracker = InvestmentTracker.__new__(InvestmentTracker)
    tracker._holding_years = 3.0
    tracker._ev_provider = MagicMock()
    tracker._fund_calc = MagicMock()

    roi = tracker._build_company_roi(make_nvda_view(), current_ev_mm=2_200_000.0)
    assert roi.ev_uplift_mm > 0
    assert roi.ev_uplift_pct > 0


# ── 5. Status classification ───────────────────────────────────────────────────

@pytest.mark.parametrize("org_air,delta,expected_status", [
    (75.0,  10.0, "on_track"),   # high score, improving
    (60.0,   0.0, "on_track"),   # on threshold, flat
    (50.0,   2.0, "watch"),      # below 55 but improving
    (45.0,  -3.0, "watch"),      # below 55, slight decline (not > 5)
    (38.0,   0.0, "at_risk"),    # below 40
    (60.0,  -8.0, "at_risk"),    # big decline
    (35.0, -10.0, "at_risk"),    # both triggers
])
def test_status_classification(org_air, delta, expected_status):
    """Status is classified correctly based on org_air and delta."""
    from investment_tracker.investment_tracker import InvestmentTracker
    status = InvestmentTracker._compute_status(org_air, delta)
    assert status == expected_status


# ── 6. Fund-level aggregation ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_fund_roi_summary_aggregates_correctly():
    """FundROISummary has correct company_count and status counts."""
    from investment_tracker.investment_tracker import InvestmentTracker

    views = [make_nvda_view(), make_jpm_view(), make_ge_view()]
    ev_map = {
        "uuid-nvda": 2_200_000.0,
        "uuid-jpm":    550_000.0,
        "uuid-ge":      90_000.0,
    }

    svc = MagicMock()
    svc.get_portfolio_view = AsyncMock(return_value=views)

    ev_provider = MagicMock()
    ev_provider.get_enterprise_values = AsyncMock(return_value=ev_map)

    tracker = InvestmentTracker(portfolio_service=svc)
    tracker._ev_provider = ev_provider

    summary = await tracker.get_fund_roi_summary("test_fund")

    assert summary.company_count == 3
    assert summary.fund_id == "test_fund"
    assert summary.total_ev_mm > 0
    assert summary.at_risk_count >= 1    # GE is at risk
    assert summary.on_track_count >= 1   # NVDA is on track
    assert summary.avg_moic > 0
    assert len(summary.companies) == 3


# ── 7. CS1-CS4 integration — not hardcoded ────────────────────────────────────

@pytest.mark.asyncio
async def test_no_hardcoded_data_company():
    """
    CRITICAL: get_company_roi() must call portfolio service.
    If portfolio_service raises, tracker must also raise (not return hardcoded data).
    """
    from investment_tracker.investment_tracker import InvestmentTracker

    failing_svc = MagicMock()
    failing_svc.get_company_view = AsyncMock(
        side_effect=ConnectionError("CS3 not running")
    )

    tracker = InvestmentTracker(portfolio_service=failing_svc)

    with pytest.raises(Exception):
        await tracker.get_company_roi("NVDA")


@pytest.mark.asyncio
async def test_no_hardcoded_data_fund():
    """
    CRITICAL: get_fund_roi_summary() must call portfolio service.
    If portfolio_service raises, tracker must also raise.
    """
    from investment_tracker.investment_tracker import InvestmentTracker

    failing_svc = MagicMock()
    failing_svc.get_portfolio_view = AsyncMock(
        side_effect=ConnectionError("CS1 not running")
    )

    tracker = InvestmentTracker(portfolio_service=failing_svc)

    with pytest.raises(Exception):
        await tracker.get_fund_roi_summary("default")


@pytest.mark.asyncio
async def test_portfolio_service_called_once_per_company(mock_portfolio_service, mock_ev_provider):
    """portfolio_service.get_company_view() is called exactly once."""
    from investment_tracker.investment_tracker import InvestmentTracker

    tracker = InvestmentTracker(portfolio_service=mock_portfolio_service)
    tracker._ev_provider = mock_ev_provider

    await tracker.get_company_roi("NVDA")
    mock_portfolio_service.get_company_view.assert_called_once_with("NVDA")


# ── 8. Module-level __init__ exports ──────────────────────────────────────────

def test_package_exports():
    """investment_tracker package exports all expected symbols."""
    import investment_tracker as pkg
    assert hasattr(pkg, "InvestmentTracker")
    assert hasattr(pkg, "CompanyROI")
    assert hasattr(pkg, "FundROISummary")
    assert hasattr(pkg, "EBITDAScenarios")
    assert hasattr(pkg, "get_investment_tracker")
    assert hasattr(pkg, "render_roi_company_card")