"""
Tests for EnterpriseValueProvider — covers all 4 fallback tiers.

Run with:
    pytest tests/cs5/test_ev_provider.py -v
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from dataclasses import dataclass
from typing import Optional

# ── consistent import path matching your project layout ──────────────
# ev_provider.py lives at:
#   app/services/analytics/ev_provider.py
# so the import is always:
#   from app.services.analytics.ev_provider import ...
#
# patch target is:
#   app.services.analytics.ev_provider.yf
# because ev_provider.py does: import yfinance as yf
# ─────────────────────────────────────────────────────────────────────

PATCH_YF = "app.services.analytics.ev_provider.yf"


# ─────────────────────────────────────────────
# Minimal stub for PortfolioCompanyView
# ─────────────────────────────────────────────
@dataclass
class MockView:
    company_id: str
    ticker: str
    sector: str
    org_air: float = 65.0
    vr_score: float = 60.0
    hr_score: float = 55.0
    synergy_score: float = 5.0
    confidence_interval: tuple = (55.0, 75.0)
    dimension_scores: dict = None
    entry_org_air: float = 50.0
    delta_since_entry: float = 15.0
    evidence_count: int = 10
    name: str = "Mock Company"

    def __post_init__(self):
        if self.dimension_scores is None:
            self.dimension_scores = {}


# ─────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────
@pytest.fixture
def nvda_view():
    return MockView(company_id="uuid-nvda", ticker="NVDA", sector="technology")

@pytest.fixture
def private_view():
    return MockView(company_id="uuid-acme", ticker="ACME", sector="healthcare")

@pytest.fixture
def mock_cs1_client():
    client = MagicMock()
    company = MagicMock()
    company.revenue_mm = 200.0
    client.get_company_by_ticker = AsyncMock(return_value=company)
    return client

@pytest.fixture
def mock_cs1_no_revenue():
    client = MagicMock()
    company = MagicMock()
    company.revenue_mm = 0.0
    client.get_company_by_ticker = AsyncMock(return_value=company)
    return client

@pytest.fixture
def mock_cs1_not_found():
    client = MagicMock()
    client.get_company_by_ticker = AsyncMock(return_value=None)
    return client


# ─────────────────────────────────────────────
# Helper: build yfinance mock
# ─────────────────────────────────────────────
def make_yf_mock(enterprise_value=None, market_cap=0, total_debt=0, total_cash=0):
    """Return a mock yfinance module where yf.Ticker(x).info returns given values."""
    info = {}
    if enterprise_value is not None:
        info["enterpriseValue"] = enterprise_value
    if market_cap:
        info["marketCap"] = market_cap
    if total_debt:
        info["totalDebt"] = total_debt
    if total_cash:
        info["totalCash"] = total_cash

    ticker_instance = MagicMock()
    ticker_instance.info = info

    yf_mock = MagicMock()
    yf_mock.Ticker.return_value = ticker_instance
    return yf_mock


# ═════════════════════════════════════════════
# TIER 1 — yfinance
# ═════════════════════════════════════════════

@pytest.mark.asyncio
async def test_tier1_yfinance_direct_enterprise_value(nvda_view):
    """yfinance returns enterpriseValue directly → use it."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider

    with patch(PATCH_YF, make_yf_mock(enterprise_value=2_200_000_000_000)):
        provider = EnterpriseValueProvider()
        evs = await provider.get_enterprise_values([nvda_view])

    assert evs["uuid-nvda"] == pytest.approx(2_200_000.0, rel=0.01)


@pytest.mark.asyncio
async def test_tier1_yfinance_manual_calculation(nvda_view):
    """yfinance has no enterpriseValue but has marketCap + debt - cash."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider

    with patch(PATCH_YF, make_yf_mock(
        market_cap=2_000_000_000_000,
        total_debt=100_000_000_000,
        total_cash=50_000_000_000,
    )):
        provider = EnterpriseValueProvider()
        evs = await provider.get_enterprise_values([nvda_view])

    assert evs["uuid-nvda"] == pytest.approx(2_050_000.0, rel=0.01)


@pytest.mark.asyncio
async def test_tier1_yfinance_zero_market_cap_skips_to_next(private_view, mock_cs1_client):
    """yfinance returns market_cap=0 → skip to Tier 2."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider

    with patch(PATCH_YF, make_yf_mock(market_cap=0)):
        provider = EnterpriseValueProvider(cs1_client=mock_cs1_client)
        evs = await provider.get_enterprise_values([private_view])

    # Tier 2: 200 × 5.0 (healthcare)
    assert evs["uuid-acme"] == pytest.approx(1000.0, rel=0.01)


@pytest.mark.asyncio
async def test_tier1_yfinance_exception_skips_to_next(private_view, mock_cs1_client):
    """yfinance raises an exception → skip to Tier 2."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider

    yf_mock = MagicMock()
    yf_mock.Ticker.side_effect = Exception("network error")

    with patch(PATCH_YF, yf_mock):
        provider = EnterpriseValueProvider(cs1_client=mock_cs1_client)
        evs = await provider.get_enterprise_values([private_view])

    assert evs["uuid-acme"] == pytest.approx(1000.0, rel=0.01)


# ═════════════════════════════════════════════
# TIER 2 — CS1 revenue-based estimate
# ═════════════════════════════════════════════

@pytest.mark.asyncio
async def test_tier2_cs1_revenue_healthcare_multiple(private_view, mock_cs1_client):
    """CS1 returns revenue → EV = revenue × healthcare multiple (5.0)."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider

    with patch(PATCH_YF, make_yf_mock(market_cap=0)):
        provider = EnterpriseValueProvider(cs1_client=mock_cs1_client)
        evs = await provider.get_enterprise_values([private_view])

    assert evs["uuid-acme"] == pytest.approx(1000.0, rel=0.01)


@pytest.mark.asyncio
async def test_tier2_sector_multiples_applied_correctly():
    """Each sector gets the right revenue multiple."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider

    sectors_to_test = [
        ("technology",    8.0),
        ("manufacturing", 2.5),
        ("retail",        1.5),
    ]

    for sector, expected_multiple in sectors_to_test:
        view = MockView(company_id=f"uuid-{sector}", ticker="TEST", sector=sector)

        cs1 = MagicMock()
        company = MagicMock()
        company.revenue_mm = 100.0
        cs1.get_company_by_ticker = AsyncMock(return_value=company)

        with patch(PATCH_YF, make_yf_mock(market_cap=0)):
            provider = EnterpriseValueProvider(cs1_client=cs1)
            evs = await provider.get_enterprise_values([view])

        expected_ev = 100.0 * expected_multiple
        assert evs[f"uuid-{sector}"] == pytest.approx(expected_ev, rel=0.01), \
            f"Wrong EV for sector={sector}"


@pytest.mark.asyncio
async def test_tier2_no_cs1_client_skips_to_tier3():
    """No CS1 client → Tier 2 skipped, falls to Tier 3 hardcoded dict."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider, FALLBACK_EVS

    view = MockView(company_id="uuid-nvda", ticker="NVDA", sector="technology")

    with patch(PATCH_YF, make_yf_mock(market_cap=0)):
        provider = EnterpriseValueProvider(cs1_client=None)
        evs = await provider.get_enterprise_values([view])

    assert evs["uuid-nvda"] == FALLBACK_EVS["NVDA"]


@pytest.mark.asyncio
async def test_tier2_cs1_zero_revenue_skips_to_tier3(mock_cs1_no_revenue):
    """CS1 returns revenue=0 → skip to Tier 3."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider, FALLBACK_EVS

    view = MockView(company_id="uuid-nvda", ticker="NVDA", sector="technology")

    with patch(PATCH_YF, make_yf_mock(market_cap=0)):
        provider = EnterpriseValueProvider(cs1_client=mock_cs1_no_revenue)
        evs = await provider.get_enterprise_values([view])

    assert evs["uuid-nvda"] == FALLBACK_EVS["NVDA"]


@pytest.mark.asyncio
async def test_tier2_cs1_company_not_found_skips_to_tier3(mock_cs1_not_found):
    """CS1 returns None → skip to Tier 3."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider, FALLBACK_EVS

    view = MockView(company_id="uuid-nvda", ticker="NVDA", sector="technology")

    with patch(PATCH_YF, make_yf_mock(market_cap=0)):
        provider = EnterpriseValueProvider(cs1_client=mock_cs1_not_found)
        evs = await provider.get_enterprise_values([view])

    assert evs["uuid-nvda"] == FALLBACK_EVS["NVDA"]


# ═════════════════════════════════════════════
# TIER 3 — hardcoded FALLBACK_EVS
# ═════════════════════════════════════════════

@pytest.mark.asyncio
async def test_tier3_hardcoded_fallback_used_for_known_ticker(mock_cs1_no_revenue):
    """yfinance fails + CS1 no revenue → uses FALLBACK_EVS for known tickers."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider, FALLBACK_EVS

    view = MockView(company_id="uuid-wmt", ticker="WMT", sector="retail")

    with patch(PATCH_YF, make_yf_mock(market_cap=0)):
        provider = EnterpriseValueProvider(cs1_client=mock_cs1_no_revenue)
        evs = await provider.get_enterprise_values([view])

    assert evs["uuid-wmt"] == FALLBACK_EVS["WMT"]


# ═════════════════════════════════════════════
# TIER 4 — DEFAULT_EV_MM
# ═════════════════════════════════════════════

@pytest.mark.asyncio
async def test_tier4_default_for_completely_unknown_company(mock_cs1_not_found):
    """Brand new company unknown everywhere → DEFAULT_EV_MM = $100M."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider, DEFAULT_EV_MM

    brand_new = MockView(
        company_id="uuid-brandnew",
        ticker="ZZZZ",
        sector="manufacturing",
    )

    with patch(PATCH_YF, make_yf_mock(market_cap=0)):
        provider = EnterpriseValueProvider(cs1_client=mock_cs1_not_found)
        evs = await provider.get_enterprise_values([brand_new])

    assert evs["uuid-brandnew"] == DEFAULT_EV_MM


# ═════════════════════════════════════════════
# CACHING
# ═════════════════════════════════════════════

@pytest.mark.asyncio
async def test_cache_prevents_duplicate_yfinance_calls(nvda_view):
    """Second call for same ticker uses cache — yfinance called only once."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider

    call_count = 0

    # Patch yf at module level so the counter works inside run_in_executor
    def counting_ticker(ticker):
        nonlocal call_count
        call_count += 1
        instance = MagicMock()
        instance.info = {"enterpriseValue": 2_200_000_000_000}
        return instance

    yf_mock = MagicMock()
    yf_mock.Ticker.side_effect = counting_ticker

    provider = EnterpriseValueProvider()

    with patch(PATCH_YF, yf_mock):
        await provider.get_enterprise_values([nvda_view])   # call 1 — hits yfinance
        await provider.get_enterprise_values([nvda_view])   # call 2 — hits cache

    assert call_count == 1, f"yfinance called {call_count} times, expected 1"


# ═════════════════════════════════════════════
# BATCH — multiple companies
# ═════════════════════════════════════════════

@pytest.mark.asyncio
async def test_batch_mixed_sources(mock_cs1_client):
    """NVDA → yfinance, ACME → CS1 revenue, ZZZZ → DEFAULT_EV_MM."""
    from app.services.analytics.ev_provider import EnterpriseValueProvider, DEFAULT_EV_MM

    views = [
        MockView(company_id="uuid-nvda", ticker="NVDA", sector="technology"),
        MockView(company_id="uuid-acme", ticker="ACME", sector="healthcare"),
        MockView(company_id="uuid-zzzz", ticker="ZZZZ", sector="retail"),
    ]

    def yf_side_effect(ticker):
        info = {}
        if ticker == "NVDA":
            info["enterpriseValue"] = 2_200_000_000_000
        ticker_instance = MagicMock()
        ticker_instance.info = info
        return ticker_instance

    cs1 = MagicMock()
    async def cs1_get_company(ticker):
        if ticker == "ACME":
            c = MagicMock(); c.revenue_mm = 200.0; return c
        c = MagicMock(); c.revenue_mm = 0.0; return c
    cs1.get_company_by_ticker = cs1_get_company

    yf_mock = MagicMock()
    yf_mock.Ticker.side_effect = yf_side_effect

    with patch(PATCH_YF, yf_mock):
        provider = EnterpriseValueProvider(cs1_client=cs1)
        evs = await provider.get_enterprise_values(views)

    assert evs["uuid-nvda"] == pytest.approx(2_200_000.0, rel=0.01)
    assert evs["uuid-acme"] == pytest.approx(1000.0, rel=0.01)
    assert evs["uuid-zzzz"] == DEFAULT_EV_MM