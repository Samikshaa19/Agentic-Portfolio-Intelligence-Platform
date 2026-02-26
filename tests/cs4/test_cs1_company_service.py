"""
tests/cs4/test_cs1_company_service.py

Unit tests for CS4 Task 7.0a — CS1CompanyService (merged single file).
No Snowflake, Redis, or AWS required — pure mock-based tests.

Run:
    poetry run pytest tests/cs4/test_cs1_company_service.py -v
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from app.services.integration.cs1_company_service import (
    CS1CompanyService,
    CompanyContext,
    PortfolioSummary,
    IndustryRecord,
    FALLBACK_SECTOR_WEIGHTS,
    DEFAULT_MARKET_CAP_PERCENTILES,
    _normalise,
    _parse_weights,
)


# ---------------------------------------------------------------------------
# Helpers — build fake API responses
# ---------------------------------------------------------------------------

def make_industry(sector: str, h_r_base: float = 72.0) -> dict:
    return {
        "id": str(uuid4()),
        "name": f"{sector.title()} Industry",
        "sector": sector,
        "h_r_base": h_r_base,
        "created_at": "2024-01-01T00:00:00",
    }


def make_company(ticker: str, industry_id: str, position_factor: float = 0.1) -> dict:
    return {
        "id": str(uuid4()),
        "name": f"{ticker} Corp",
        "ticker": ticker,
        "industry_id": industry_id,
        "position_factor": position_factor,
    }


def paginated(items: list) -> dict:
    return {"items": items, "total": len(items), "page": 1,
            "page_size": 100, "total_pages": 1}


# ---------------------------------------------------------------------------
# Fixture — service with mocked httpx client
# ---------------------------------------------------------------------------

@pytest.fixture
def svc():
    """CS1CompanyService with its internal httpx client mocked out."""
    service = CS1CompanyService(base_url="http://test/api/v1")
    service._http = MagicMock()
    service._http.get = AsyncMock()
    return service


def set_responses(svc: CS1CompanyService, responses: list):
    """
    Set sequential responses for svc._http.get calls.
    Each item in responses is a dict returned as .json().
    """
    mock_responses = []
    for data in responses:
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = data
        mock_responses.append(resp)
    svc._http.get.side_effect = mock_responses


# ---------------------------------------------------------------------------
# _normalise
# ---------------------------------------------------------------------------

class TestNormalise:
    def test_lowercase(self):
        assert _normalise("Manufacturing") == "manufacturing"

    def test_spaces_become_underscores(self):
        assert _normalise("Financial Services") == "financial_services"

    def test_hyphens_become_underscores(self):
        assert _normalise("Business-Services") == "business_services"

    def test_strips_whitespace(self):
        assert _normalise("  retail  ") == "retail"

    def test_already_clean(self):
        assert _normalise("technology") == "technology"


# ---------------------------------------------------------------------------
# _parse_weights
# ---------------------------------------------------------------------------

class TestParseWeights:
    def test_sector_weights_key(self):
        raw = {"sector_weights": {"technology": {"data_infrastructure": 0.25}}}
        result = _parse_weights(raw)
        assert result["technology"]["data_infrastructure"] == 0.25

    def test_default_weights_spreads_to_all_sectors(self):
        raw = {"default_weights": {
            "data_infrastructure": 0.25, "ai_governance": 0.20,
            "technology_stack": 0.15,    "talent": 0.15,
            "leadership": 0.10,          "use_case_portfolio": 0.10,
            "culture": 0.05,
        }}
        result = _parse_weights(raw)
        assert "technology"    in result
        assert "manufacturing" in result

    def test_empty_falls_back_to_fallback(self):
        result = _parse_weights({})
        assert result == dict(FALLBACK_SECTOR_WEIGHTS)


# ---------------------------------------------------------------------------
# get_market_cap_percentile
# ---------------------------------------------------------------------------

class TestMarketCapPercentile:
    def test_known_sectors(self, svc):
        assert svc.get_market_cap_percentile("technology")    == 0.99
        assert svc.get_market_cap_percentile("financial")     == 0.80
        assert svc.get_market_cap_percentile("manufacturing") == 0.40
        assert svc.get_market_cap_percentile("services")      == 0.30

    def test_normalised_before_lookup(self, svc):
        # "Manufacturing" → "manufacturing" → 0.40
        assert svc.get_market_cap_percentile("Manufacturing") == 0.40

    def test_unknown_returns_median(self, svc):
        assert svc.get_market_cap_percentile("unknown_xyz") == 0.50

    def test_custom_config_injected(self):
        custom = {"energy": 0.55, "technology": 0.88}
        s = CS1CompanyService(market_cap_percentiles=custom)
        assert s.get_market_cap_percentile("energy")     == 0.55
        assert s.get_market_cap_percentile("technology") == 0.88

    def test_all_defaults_in_range(self, svc):
        for sector, pct in DEFAULT_MARKET_CAP_PERCENTILES.items():
            assert 0.0 <= pct <= 1.0


# ---------------------------------------------------------------------------
# _get_industry_map
# ---------------------------------------------------------------------------

class TestIndustryMap:
    @pytest.mark.asyncio
    async def test_builds_map(self, svc):
        ind = make_industry("manufacturing", 72.0)
        set_responses(svc, [paginated([ind])])

        imap = await svc._get_industry_map()

        assert len(imap) == 1
        record = list(imap.values())[0]
        assert record.sector   == "manufacturing"
        assert record.h_r_base == 72.0

    @pytest.mark.asyncio
    async def test_normalises_sector(self, svc):
        ind = make_industry("Financial Services")
        set_responses(svc, [paginated([ind])])

        imap = await svc._get_industry_map()
        assert list(imap.values())[0].sector == "financial_services"

    @pytest.mark.asyncio
    async def test_cached_on_second_call(self, svc):
        ind = make_industry("technology")
        set_responses(svc, [paginated([ind])])

        await svc._get_industry_map()
        await svc._get_industry_map()   # should use cache

        assert svc._http.get.call_count == 1

    @pytest.mark.asyncio
    async def test_multiple_industries(self, svc):
        industries = [
            make_industry("manufacturing"),
            make_industry("financial"),
            make_industry("technology"),
        ]
        set_responses(svc, [paginated(industries)])

        imap = await svc._get_industry_map()
        assert len(imap) == 3


# ---------------------------------------------------------------------------
# get_available_sectors
# ---------------------------------------------------------------------------

class TestGetAvailableSectors:
    @pytest.mark.asyncio
    async def test_returns_sectors_from_api(self, svc):
        set_responses(svc, [paginated([
            make_industry("manufacturing"),
            make_industry("retail"),
        ])])
        sectors = await svc.get_available_sectors()
        assert "manufacturing" in sectors
        assert "retail"        in sectors

    @pytest.mark.asyncio
    async def test_new_sector_included_automatically(self, svc):
        set_responses(svc, [paginated([make_industry("energy")])])
        sectors = await svc.get_available_sectors()
        assert "energy" in sectors

    @pytest.mark.asyncio
    async def test_sorted_and_unique(self, svc):
        set_responses(svc, [paginated([
            make_industry("retail"),
            make_industry("retail"),        # duplicate
            make_industry("manufacturing"),
        ])])
        sectors = await svc.get_available_sectors()
        assert sectors == sorted(set(sectors))
        assert sectors.count("retail") == 1


# ---------------------------------------------------------------------------
# _build_context
# ---------------------------------------------------------------------------

class TestBuildContext:
    def _imap(self, industry_id: str, sector: str, h_r_base: float = 72.0):
        return {
            industry_id: IndustryRecord(
                id=industry_id,
                name=f"{sector} Ind",
                sector=sector,
                h_r_base=h_r_base,
            )
        }

    def test_sector_from_industry_map(self, svc):
        ind_id = str(uuid4())
        ctx = svc._build_context(
            make_company("CAT", ind_id),
            self._imap(ind_id, "manufacturing"),
            FALLBACK_SECTOR_WEIGHTS,
        )
        assert ctx.sector == "manufacturing"

    def test_h_r_base_from_industry_map(self, svc):
        ind_id = str(uuid4())
        ctx = svc._build_context(
            make_company("UNH", ind_id),
            self._imap(ind_id, "healthcare", h_r_base=78.0),
            FALLBACK_SECTOR_WEIGHTS,
        )
        assert ctx.h_r_base == 78.0

    def test_market_cap_from_config(self, svc):
        ind_id = str(uuid4())
        ctx = svc._build_context(
            make_company("NVDA", ind_id),
            self._imap(ind_id, "technology"),
            FALLBACK_SECTOR_WEIGHTS,
        )
        assert ctx.market_cap_percentile == DEFAULT_MARKET_CAP_PERCENTILES["technology"]

    def test_dimension_weights_match_sector(self, svc):
        ind_id = str(uuid4())
        ctx = svc._build_context(
            make_company("CAT", ind_id),
            self._imap(ind_id, "manufacturing"),
            FALLBACK_SECTOR_WEIGHTS,
        )
        assert ctx.dimension_weights == FALLBACK_SECTOR_WEIGHTS["manufacturing"]

    def test_unknown_industry_id_falls_back(self, svc):
        ctx = svc._build_context(
            make_company("X", str(uuid4())),
            {},   # empty map — industry not found
            FALLBACK_SECTOR_WEIGHTS,
        )
        assert ctx.sector   == "services"
        assert ctx.h_r_base == 0.0

    def test_position_factor_from_company(self, svc):
        ind_id = str(uuid4())
        company = make_company("GS", ind_id, position_factor=0.75)
        ctx = svc._build_context(
            company,
            self._imap(ind_id, "financial"),
            FALLBACK_SECTOR_WEIGHTS,
        )
        assert ctx.position_factor == 0.75


# ---------------------------------------------------------------------------
# get_company_context
# ---------------------------------------------------------------------------

class TestGetCompanyContext:
    @pytest.mark.asyncio
    async def test_returns_context(self, svc):
        ind     = make_industry("manufacturing", 72.0)
        company = make_company("CAT", ind["id"])

        set_responses(svc, [
            paginated([company]),        # _find_by_ticker
            paginated([ind]),            # _get_industry_map
            {"default_weights": {}},     # _get_weights → falls back
        ])

        ctx = await svc.get_company_context("CAT")
        assert ctx is not None
        assert ctx.ticker == "CAT"
        assert ctx.sector == "manufacturing"

    @pytest.mark.asyncio
    async def test_returns_none_for_unknown_ticker(self, svc):
        set_responses(svc, [paginated([])])   # empty results
        ctx = await svc.get_company_context("FAKE")
        assert ctx is None

    @pytest.mark.asyncio
    async def test_cached_on_second_call(self, svc):
        ind     = make_industry("retail")
        company = make_company("WMT", ind["id"])

        set_responses(svc, [
            paginated([company]),
            paginated([ind]),
            {"default_weights": {}},
        ])

        await svc.get_company_context("WMT")
        await svc.get_company_context("WMT")   # from cache

        # Only 3 HTTP calls total — second call hits cache
        assert svc._http.get.call_count == 3


# ---------------------------------------------------------------------------
# get_sector
# ---------------------------------------------------------------------------

class TestGetSector:
    @pytest.mark.asyncio
    async def test_returns_sector(self, svc):
        ind     = make_industry("financial")
        company = make_company("JPM", ind["id"])

        set_responses(svc, [
            paginated([company]),
            paginated([ind]),
            {"default_weights": {}},
        ])
        sector = await svc.get_sector("JPM")
        assert sector == "financial"

    @pytest.mark.asyncio
    async def test_fallback_for_unknown(self, svc):
        set_responses(svc, [paginated([])])
        sector = await svc.get_sector("NOTREAL")
        assert sector == "services"


# ---------------------------------------------------------------------------
# get_all_companies
# ---------------------------------------------------------------------------

class TestGetAllCompanies:
    @pytest.mark.asyncio
    async def test_returns_all_companies(self, svc):
        ind      = make_industry("manufacturing")
        companies = [
            make_company("CAT", ind["id"]),
            make_company("DE",  ind["id"]),
        ]
        set_responses(svc, [
            paginated([ind]),            # _get_industry_map
            {"default_weights": {}},     # _get_weights
            paginated(companies),        # get /companies
        ])
        summary = await svc.get_all_companies()
        assert summary.total == 2
        tickers = {c.ticker for c in summary.companies}
        assert tickers == {"CAT", "DE"}

    @pytest.mark.asyncio
    async def test_sector_filter(self, svc):
        mfg = make_industry("manufacturing")
        fin = make_industry("financial")
        companies = [
            make_company("CAT", mfg["id"]),
            make_company("JPM", fin["id"]),
        ]
        set_responses(svc, [
            paginated([mfg, fin]),
            {"default_weights": {}},
            paginated(companies),
        ])
        summary = await svc.get_all_companies(sector_filter="financial")
        assert summary.total == 1
        assert summary.companies[0].ticker == "JPM"

    @pytest.mark.asyncio
    async def test_by_sector_grouping(self, svc):
        mfg      = make_industry("manufacturing")
        companies = [
            make_company("CAT", mfg["id"]),
            make_company("DE",  mfg["id"]),
        ]
        set_responses(svc, [
            paginated([mfg]),
            {"default_weights": {}},
            paginated(companies),
        ])
        summary = await svc.get_all_companies()
        assert "manufacturing" in summary.by_sector
        assert len(summary.by_sector["manufacturing"]) == 2


# ---------------------------------------------------------------------------
# Cache invalidation
# ---------------------------------------------------------------------------

class TestCache:
    @pytest.mark.asyncio
    async def test_invalidate_ticker_clears_context(self, svc):
        ind     = make_industry("retail")
        company = make_company("WMT", ind["id"])

        set_responses(svc, [
            paginated([company]),        # first fetch:  _find_by_ticker
            paginated([ind]),            # first fetch:  _get_industry_map
            {"default_weights": {}},     # first fetch:  _get_weights
            paginated([company]),        # second fetch: _find_by_ticker (ctx cache busted)
            # industry map → still cached (own TTL), no HTTP call
            # weights      → still cached (_weights_cache), no HTTP call
        ])

        await svc.get_company_context("WMT")
        svc.invalidate_cache("WMT")             # clears ctx:WMT only
        await svc.get_company_context("WMT")

        # 4 calls total: 3 on first fetch + 1 on second (only ticker re-fetched)
        assert svc._http.get.call_count == 4

    def test_clear_all(self, svc):
        svc._cache.set("some_key", "value", 999)
        svc._weights_cache = {"technology": {}}
        svc.invalidate_cache()                  # clear everything
        assert svc._cache.get("some_key") is None
        assert svc._weights_cache is None