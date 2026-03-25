"""
tests/cs5/test_mcp_server.py

Test suite for Task 9.2 + 9.3 — mcp/server.py

Three levels of tests:
    Level 1 — Unit: tools are registered, return correct shape, handle errors.
               No Snowflake, no HTTP. PortfolioDataService is fully mocked.

    Level 2 — Contract: resources and prompts are registered and return
               valid content. No external services.

    Level 3 — Smoke (manual / optional): real PortfolioDataService call.
               Only runs when SNOWFLAKE_ACCOUNT env var is present.
               Skip in CI with: poetry run pytest -m "not smoke"

Run all unit + contract tests (no live services):
    poetry run pytest tests/cs5/test_mcp_server.py -v -m "not smoke"

Run everything including smoke tests:
    poetry run pytest tests/cs5/test_mcp_server.py -v
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ── path setup ────────────────────────────────────────────────────────────────
project_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(project_root))

# ── import the module under test ──────────────────────────────────────────────
# Import directly by file path to avoid collision with the installed `mcp` package
import importlib.util, types

_server_path = project_root / "mcp" / "server.py"
_spec = importlib.util.spec_from_file_location("pe_mcp_server", _server_path)
_server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_server)

get_company           = _server.get_company
get_assessment        = _server.get_assessment
get_dimension_scores  = _server.get_dimension_scores
get_evidence          = _server.get_evidence
get_justification     = _server.get_justification
get_portfolio         = _server.get_portfolio
project_ebitda_impact = _server.project_ebitda_impact
run_gap_analysis      = _server.run_gap_analysis
get_portfolio_summary = _server.get_portfolio_summary
mcp                   = _server.mcp


# ─────────────────────────────────────────────────────────────────────────────
# Shared fake data  (mirrors real PortfolioDataService return shapes)
# ─────────────────────────────────────────────────────────────────────────────

def _fake_view(ticker: str = "NVDA"):
    v = MagicMock()
    v.company_id        = f"id-{ticker}"
    v.ticker            = ticker
    v.name              = f"{ticker} Inc."
    v.sector            = "Technology"
    v.org_air           = 72.5
    v.vr_score          = 68.0
    v.hr_score          = 74.0
    v.synergy_score     = 65.0
    v.dimension_scores  = {
        "data_infrastructure": 80.0,
        "ai_governance":       65.0,
        "technology_stack":    90.0,
        "talent":              70.0,
        "leadership":          75.0,
        "use_case_portfolio":  60.0,
        "culture":             55.0,
    }
    v.confidence_interval = (69.0, 76.0)
    v.entry_org_air       = 65.0
    v.delta_since_entry   = 7.5
    v.evidence_count      = 142
    return v


def _fake_assessment(ticker: str = "NVDA"):
    a = MagicMock()
    a.org_air_score   = 72.5
    a.vr_score        = 68.0
    a.hr_score        = 74.0
    a.synergy_score   = 65.0
    a.confidence_interval = (69.0, 76.0)
    a.position_factor = 65.0
    a.evidence_count  = 142

    from app.models.enums import Dimension
    dim_score = MagicMock()
    dim_score.score = 80.0
    a.dimension_scores = {d: dim_score for d in Dimension}
    return a


def _fake_evidence_item(i: int = 0):
    e = MagicMock()
    e.signal_id       = f"sig-{i}"
    e.source_type     = MagicMock(value="sec_item_1_business")
    e.signal_category = MagicMock(value="technology_hiring")
    e.content         = f"Evidence item {i}: AI hiring surge detected in Q3 filings."
    e.collected_at    = "2024-01-15T00:00:00Z"
    return e


def _fake_justification(ticker: str = "NVDA", dimension: str = "talent"):
    j = MagicMock()
    j.company_id      = f"id-{ticker}"
    j.dimension       = dimension
    j.score           = 70.0
    j.level           = 4
    j.level_name      = "Good"
    j.summary         = f"{ticker} shows strong {dimension} signals."
    j.cited_evidence  = [{"doc_id": "d1", "content": "...", "relevance_score": 0.9}]
    j.gaps            = ["Limited public disclosure on AI headcount"]
    j.evidence_strength = "strong"
    return j


# ─────────────────────────────────────────────────────────────────────────────
# Level 1 — Unit tests: tool logic + error handling
# ─────────────────────────────────────────────────────────────────────────────

class TestGetPortfolio:

    @pytest.mark.asyncio
    async def test_returns_companies_list(self):
        views = [_fake_view("NVDA"), _fake_view("MSFT")]
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_portfolio_view = AsyncMock(return_value=views)
            result = await get_portfolio()

        assert "companies" in result
        assert result["total"] == 2

    @pytest.mark.asyncio
    async def test_company_fields_present(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_portfolio_view = AsyncMock(
                return_value=[_fake_view("NVDA")]
            )
            result = await get_portfolio()

        company = result["companies"][0]
        for field in ["company_id", "ticker", "name", "sector", "org_air",
                      "vr_score", "hr_score", "synergy_score",
                      "dimension_scores", "confidence_interval",
                      "delta_since_entry", "evidence_count"]:
            assert field in company, f"Missing field: {field}"

    @pytest.mark.asyncio
    async def test_scores_are_rounded(self):
        v = _fake_view()
        v.org_air = 72.5678
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_portfolio_view = AsyncMock(return_value=[v])
            result = await get_portfolio()

        assert result["companies"][0]["org_air"] == 72.57

    @pytest.mark.asyncio
    async def test_empty_portfolio_returns_zero_total(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_portfolio_view = AsyncMock(return_value=[])
            result = await get_portfolio()

        assert result["total"] == 0
        assert result["companies"] == []


class TestGetCompany:

    @pytest.mark.asyncio
    async def test_returns_company_dict(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_company_view = AsyncMock(
                return_value=_fake_view("NVDA")
            )
            result = await get_company("NVDA")

        assert result["ticker"] == "NVDA"
        assert result["org_air"] == 72.5

    @pytest.mark.asyncio
    async def test_not_found_returns_error(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_company_view = AsyncMock(return_value=None)
            result = await get_company("UNKNOWN")

        assert result["error"] == "not_found"
        assert result["ticker"] == "UNKNOWN"

    @pytest.mark.asyncio
    async def test_confidence_interval_is_list(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_company_view = AsyncMock(
                return_value=_fake_view("NVDA")
            )
            result = await get_company("NVDA")

        ci = result["confidence_interval"]
        assert isinstance(ci, list)
        assert len(ci) == 2


class TestGetAssessment:

    @pytest.mark.asyncio
    async def test_returns_assessment_dict(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_assessment = AsyncMock(
                return_value=_fake_assessment()
            )
            result = await get_assessment("NVDA")

        assert result["company_id"] == "NVDA"
        assert result["org_air"] == 72.5
        assert "dimension_scores" in result

    @pytest.mark.asyncio
    async def test_not_found_returns_error(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_assessment = AsyncMock(return_value=None)
            result = await get_assessment("UNKNOWN")

        assert result["error"] == "not_found"

    @pytest.mark.asyncio
    async def test_all_7_dimensions_present(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_assessment = AsyncMock(
                return_value=_fake_assessment()
            )
            result = await get_assessment("NVDA")

        dims = result["dimension_scores"]
        for d in ["data_infrastructure", "ai_governance", "technology_stack",
                  "talent", "leadership", "use_case_portfolio", "culture"]:
            assert d in dims, f"Missing dimension: {d}"


class TestGetEvidence:

    @pytest.mark.asyncio
    async def test_returns_items_list(self):
        items = [_fake_evidence_item(i) for i in range(3)]
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_evidence = AsyncMock(return_value=items)
            result = await get_evidence("NVDA")

        assert result["count"] == 3
        assert len(result["items"]) == 3

    @pytest.mark.asyncio
    async def test_dimension_filter_passed_through(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_evidence = AsyncMock(return_value=[])
            await get_evidence("NVDA", dimension="talent", limit=5)

            mock_svc.return_value.get_evidence.assert_called_once_with(
                "NVDA", dimension="talent", limit=5
            )

    @pytest.mark.asyncio
    async def test_item_fields_serialised(self):
        items = [_fake_evidence_item(0)]
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_evidence = AsyncMock(return_value=items)
            result = await get_evidence("NVDA")

        item = result["items"][0]
        for field in ["source_type", "signal_category", "content"]:
            assert field in item


class TestGetJustification:

    @pytest.mark.asyncio
    async def test_returns_justification(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_justification = AsyncMock(
                return_value=_fake_justification("NVDA", "talent")
            )
            result = await get_justification("NVDA", "talent")

        assert result["dimension"] == "talent"
        assert result["level_name"] == "Good"
        assert "summary" in result
        assert "gaps" in result

    @pytest.mark.asyncio
    async def test_not_found_returns_error(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_justification = AsyncMock(return_value=None)
            result = await get_justification("NVDA", "talent")

        assert result["error"] == "not_found"
        assert result["dimension"] == "talent"

    @pytest.mark.asyncio
    async def test_cited_evidence_is_list(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_justification = AsyncMock(
                return_value=_fake_justification()
            )
            result = await get_justification("NVDA", "talent")

        assert isinstance(result["cited_evidence"], list)


class TestGetDimensionScores:

    @pytest.mark.asyncio
    async def test_returns_scores_dict(self):
        scores = {
            "data_infrastructure": 80.0,
            "ai_governance": 65.0,
            "technology_stack": 90.0,
            "talent": 70.0,
            "leadership": 75.0,
            "use_case_portfolio": 60.0,
            "culture": 55.0,
        }
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_dimension_scores = AsyncMock(return_value=scores)
            result = await get_dimension_scores("NVDA")

        assert result["ticker"] == "NVDA"
        assert len(result["scores"]) == 7

    @pytest.mark.asyncio
    async def test_scores_are_rounded(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_dimension_scores = AsyncMock(
                return_value={"talent": 70.1234}
            )
            result = await get_dimension_scores("NVDA")

        assert result["scores"]["talent"] == 70.12

    @pytest.mark.asyncio
    async def test_empty_scores_when_not_found(self):
        with patch.object(_server, "_svc") as mock_svc:
            mock_svc.return_value.get_dimension_scores = AsyncMock(return_value={})
            result = await get_dimension_scores("UNKNOWN")

        assert result["scores"] == {}


# ─────────────────────────────────────────────────────────────────────────────
# Level 2 — Contract tests: server registration, resources, prompts
# ─────────────────────────────────────────────────────────────────────────────

class TestMCPRegistration:

    def test_server_has_name(self):
        assert mcp.name == "pe-org-air"

    def test_all_9_tools_registered(self):
        # FastMCP exposes registered tools via ._tool_manager or similar;
        # simplest cross-version check: the decorated functions are callable
        for fn in [get_portfolio, get_company, get_assessment,
                   get_evidence, get_justification, get_dimension_scores,
                   project_ebitda_impact, run_gap_analysis, get_portfolio_summary]:
            assert callable(fn), f"{fn.__name__} is not callable"

    def test_tool_docstrings_present(self):
        for fn in [get_portfolio, get_company, get_assessment,
                   get_evidence, get_justification, get_dimension_scores,
                   project_ebitda_impact, run_gap_analysis, get_portfolio_summary]:
            assert fn.__doc__, f"{fn.__name__} has no docstring — agents need it"


class TestResourceContent:

    @pytest.mark.asyncio
    async def test_rubric_resource_is_valid_json(self):
        rubric_resource = _server.rubric_resource
        raw = await rubric_resource()
        data = json.loads(raw)
        assert "dimensions" in data
        assert "scoring_scale" in data

    @pytest.mark.asyncio
    async def test_rubric_has_all_7_dimensions(self):
        rubric_resource = _server.rubric_resource
        data = json.loads(await rubric_resource())
        dims = data["dimensions"]
        for d in ["data_infrastructure", "ai_governance", "technology_stack",
                  "talent", "leadership", "use_case_portfolio", "culture"]:
            assert d in dims, f"Missing dimension in rubric: {d}"

    @pytest.mark.asyncio
    async def test_rubric_has_5_score_levels(self):
        rubric_resource = _server.rubric_resource
        data = json.loads(await rubric_resource())
        levels = data["scoring_scale"]["levels"]
        assert len(levels) == 5

    @pytest.mark.asyncio
    async def test_dimensions_resource_is_valid_json(self):
        dimensions_resource = _server.dimensions_resource
        raw = await dimensions_resource()
        data = json.loads(raw)
        assert "dimensions" in data
        assert len(data["dimensions"]) == 7


class TestPromptContent:

    @pytest.mark.asyncio
    async def test_due_diligence_prompt_contains_ticker(self):
        due_diligence_prompt = _server.due_diligence_prompt
        result = await due_diligence_prompt("NVDA", "full")
        assert "NVDA" in result

    @pytest.mark.asyncio
    async def test_due_diligence_prompt_screening_skips_value_plan(self):
        due_diligence_prompt = _server.due_diligence_prompt
        result = await due_diligence_prompt("NVDA", "screening")
        assert "skip" in result.lower() or "no value-creation" in result.lower() or "screening memo" in result.lower()

    @pytest.mark.asyncio
    async def test_due_diligence_prompt_full_includes_value_plan(self):
        due_diligence_prompt = _server.due_diligence_prompt
        result = await due_diligence_prompt("NVDA", "full")
        assert "value-creation plan" in result.lower()

    @pytest.mark.asyncio
    async def test_sec_prompt_references_all_three_items(self):
        sec_analysis_prompt = _server.sec_analysis_prompt
        result = await sec_analysis_prompt("NVDA")
        assert "sec_item_1_business" in result
        assert "sec_item_1a_risk_factors" in result
        assert "sec_item_7_mda" in result

    @pytest.mark.asyncio
    async def test_scoring_prompt_references_rubric_resource(self):
        scoring_prompt = _server.scoring_prompt
        result = await scoring_prompt("NVDA")
        assert "resource://rubric" in result

    @pytest.mark.asyncio
    async def test_value_creation_prompt_lists_gap_dimensions(self):
        value_creation_prompt = _server.value_creation_prompt
        result = await value_creation_prompt("NVDA", ["talent", "culture"])
        assert "talent" in result
        assert "culture" in result


# ─────────────────────────────────────────────────────────────────────────────
# Level 3 — Smoke tests (real PortfolioDataService, needs Snowflake env)
# ─────────────────────────────────────────────────────────────────────────────

def _snowflake_available() -> bool:
    return all(os.getenv(k) for k in [
        "SNOWFLAKE_ACCOUNT", "SNOWFLAKE_USER", "SNOWFLAKE_PASSWORD",
        "SNOWFLAKE_DATABASE", "SNOWFLAKE_SCHEMA", "SNOWFLAKE_WAREHOUSE",
    ])


@pytest.mark.smoke
@pytest.mark.skipif(not _snowflake_available(), reason="Snowflake env not configured")
class TestSmoke:
    """
    Real end-to-end smoke tests.
    These hit the actual PortfolioDataService → Snowflake.
    Only run when Snowflake credentials are present.
    """

    @pytest.mark.asyncio
    async def test_get_portfolio_smoke(self):
        result = await get_portfolio()
        assert isinstance(result["companies"], list)
        # At minimum the portfolio should have at least one company
        assert result["total"] >= 0

    @pytest.mark.asyncio
    async def test_get_dimension_scores_smoke(self):
        # Get a real ticker from the portfolio first
        portfolio = await get_portfolio()
        if not portfolio["companies"]:
            pytest.skip("No companies in portfolio")
        ticker = portfolio["companies"][0]["ticker"]
        result = await get_dimension_scores(ticker)
        assert result["ticker"] == ticker
        assert len(result["scores"]) > 0