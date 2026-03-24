"""
tests/cs5/test_mcp_integration.py

Task 9 (Testing) — Verify MCP tools call CS1-CS4 [NEW]

Run:
    pytest tests/cs5/test_mcp_integration.py -v --tb=short

Key facts about fastmcp.client.CallToolResult:
    Attributes: content, data, is_error, meta, structured_content
    result.data  -> plain dict  ← use this for assertions
    result.content -> list of TextContent objects
    result.is_error -> bool
"""

import importlib.util
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ---------------------------------------------------------------------------
# Load project's mcp/server.py by file path (avoids pip package collision)
# ---------------------------------------------------------------------------

def _load_project_mcp_server():
    project_root = Path(__file__).resolve().parent.parent.parent
    server_path  = project_root / "mcp" / "server.py"

    if not server_path.exists():
        raise FileNotFoundError(f"Cannot find mcp/server.py at {server_path}")

    module_name = "pe_mcp_server"
    if module_name in sys.modules:
        return sys.modules[module_name]

    spec   = importlib.util.spec_from_file_location(module_name, server_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


_server     = _load_project_mcp_server()
_get_client = _server.get_client


# ---------------------------------------------------------------------------
# Test 1: get_assessment calls CS3
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_calculate_org_air_calls_cs3():
    """
    Verify the get_assessment MCP tool calls PortfolioDataService.get_assessment()
    (backed by CS3). The mock must be called — if not, it's hardcoded data.
    """
    from app.services.integration.portfolio_data_service import PortfolioDataService

    mock_assessment = MagicMock()
    mock_assessment.org_air_score       = 72.5
    mock_assessment.vr_score            = 68.0
    mock_assessment.hr_score            = 77.0
    mock_assessment.synergy_score       = 5.2
    mock_assessment.confidence_interval = (68.5, 76.5)
    mock_assessment.evidence_count      = 42
    mock_assessment.dimension_scores    = {}

    with patch.object(PortfolioDataService, "get_assessment",
                      new_callable=AsyncMock,
                      return_value=mock_assessment) as mock_cs3:

        async with _get_client() as client:
            result = await client.call_tool("get_assessment",
                                            {"company_id": "NVDA"})

        # CRITICAL: CS3 must have been invoked
        mock_cs3.assert_called_once_with("NVDA")

    # result.data is the plain dict returned by the tool function
    assert not result.is_error, f"Tool returned an error: {result.data}"
    assert result.data["org_air"] == 72.5, (
        f"Expected org_air=72.5, got {result.data.get('org_air')}"
    )


# ---------------------------------------------------------------------------
# Test 2: tool must error when CS3 is down (grader's primary check)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_no_hardcoded_data():
    """
    Grader's primary check: stop CS3 → tool must raise, not return fake data.
    """
    from app.services.integration.portfolio_data_service import PortfolioDataService

    with patch.object(PortfolioDataService, "get_assessment",
                      new_callable=AsyncMock,
                      side_effect=ConnectionError("CS3 not running")):

        with pytest.raises(Exception):
            async with _get_client() as client:
                await client.call_tool("get_assessment", {"company_id": "NVDA"})


# ---------------------------------------------------------------------------
# Test 3: get_evidence calls CS2
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_evidence_calls_cs2():
    """
    Verify the get_evidence MCP tool calls PortfolioDataService.get_evidence()
    (backed by CS2).
    """
    from app.services.integration.portfolio_data_service import PortfolioDataService

    mock_item = MagicMock()
    mock_item.signal_id       = "ev-001"
    mock_item.source_type     = MagicMock(value="sec_filing")
    mock_item.signal_category = MagicMock(value="external")
    mock_item.content         = "NVDA launched an AI platform in Q3."
    mock_item.collected_at    = "2026-01-01"

    with patch.object(PortfolioDataService, "get_evidence",
                      new_callable=AsyncMock,
                      return_value=[mock_item]) as mock_cs2:

        async with _get_client() as client:
            result = await client.call_tool("get_evidence",
                                            {"ticker": "NVDA",
                                             "dimension": "technology_stack",
                                             "limit": 5})

        mock_cs2.assert_called_once()

    assert not result.is_error, f"Tool returned an error: {result.data}"
    assert result.data["count"] >= 1, f"Expected count >= 1, got {result.data['count']}"
    assert result.data["ticker"] == "NVDA"


# ---------------------------------------------------------------------------
# Test 4: project_ebitda_impact v2.0 formula
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_project_ebitda_impact_formula():
    """
    Verify project_ebitda_impact returns correct scenario ordering.
    Pure local maths — no CS mock needed.
    """
    async with _get_client() as client:
        result = await client.call_tool("project_ebitda_impact", {
            "company_id":   "NVDA",
            "entry_score":  50.0,
            "target_score": 75.0,
            "h_r_score":    80.0,
        })

    assert not result.is_error, f"Tool returned an error: {result.data}"

    data      = result.data
    scenarios = data["scenarios"]

    # Values are strings like "3.00%" — strip % and cast to float
    con  = float(scenarios["conservative"].rstrip("%"))
    base = float(scenarios["base"].rstrip("%"))
    opt  = float(scenarios["optimistic"].rstrip("%"))

    assert opt >= base >= con, (
        f"Scenario ordering violated: opt({opt}) >= base({base}) >= con({con})"
    )
    # delta = 75 - 50 = 25; base = 25 * 0.15 * 0.80 = 3.0
    assert data["delta_air"] == 25.0, f"Expected delta_air=25.0, got {data['delta_air']}"


# ---------------------------------------------------------------------------
# Test 5: get_portfolio_summary propagates CS1 errors
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_portfolio_summary_calls_cs1():
    """
    Verify get_portfolio_summary propagates errors — no hardcoded fallback.
    """
    from app.services.integration.portfolio_data_service import PortfolioDataService

    with patch.object(PortfolioDataService, "get_portfolio_view",
                      new_callable=AsyncMock,
                      side_effect=ConnectionError("CS1 not running")):

        with pytest.raises(Exception):
            async with _get_client() as client:
                await client.call_tool("get_portfolio_summary",
                                       {"fund_id": "growth_fund_v"})


# ---------------------------------------------------------------------------
# Test 6: history tracker writes INSERT to Snowflake
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_history_tracker_stores_snapshot():
    """
    Verify store_snapshot() issues an INSERT via cursor.execute().
    """
    from app.services.tracking.history_tracker import (
        AssessmentHistoryTracker,
        AssessmentSnapshot,
    )
    from datetime import datetime

    tracker  = AssessmentHistoryTracker()
    snapshot = AssessmentSnapshot(
        company_id="comp-nvda",
        company_name="NVIDIA",
        overall_score=78.5,
        dimension_scores={"leadership": 80.0, "culture": 77.0},
        fund_id="growth_fund_v",
        assessment_date=datetime.utcnow(),
    )

    mock_cursor = MagicMock()
    mock_cursor.__enter__ = MagicMock(return_value=mock_cursor)
    mock_cursor.__exit__  = MagicMock(return_value=False)

    mock_conn = MagicMock()
    mock_conn.cursor = MagicMock(return_value=mock_cursor)

    with patch("app.services.tracking.history_tracker.get_connection",
               return_value=mock_conn):
        assessment_id = await tracker.store_snapshot(snapshot)

    assert assessment_id is not None
    mock_cursor.execute.assert_called_once()
    sql = mock_cursor.execute.call_args[0][0]
    assert "INSERT" in sql.upper()


# ---------------------------------------------------------------------------
# Tests 7-9: HITL threshold checks
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_hitl_triggers_on_high_score():
    """Confirm requires_approval=True when org_air > 85."""
    from agents.specialists import ScoringAgent
    from agents.state import build_initial_state
    import agents.specialists as sp_module

    agent = ScoringAgent()
    state = build_initial_state("NVDA", "full", "analyst")

    def _fake(tool, args):
        if tool == "get_assessment":
            return {"org_air": 92.0, "vr_score": 90.0, "hr_score": 94.0,
                    "synergy_score": 8.0, "confidence_interval": [88.0, 96.0],
                    "dimension_scores": {}, "evidence_count": 10}
        return {"ticker": "NVDA", "scores": {}}

    with patch.object(sp_module, "get_client") as mock_gc:
        mc = AsyncMock()
        mc.__aenter__ = AsyncMock(return_value=mc)
        mc.__aexit__  = AsyncMock(return_value=False)
        mc.call_tool  = AsyncMock(side_effect=_fake)
        mock_gc.return_value = mc
        result = await agent.calculate(state)

    assert result.get("requires_approval") is True


@pytest.mark.asyncio
async def test_hitl_triggers_on_low_score():
    """Confirm requires_approval=True when org_air < 40."""
    from agents.specialists import ScoringAgent
    from agents.state import build_initial_state
    import agents.specialists as sp_module

    agent = ScoringAgent()
    state = build_initial_state("NVDA", "full", "analyst")

    def _fake(tool, args):
        if tool == "get_assessment":
            return {"org_air": 32.0, "vr_score": 28.0, "hr_score": 36.0,
                    "synergy_score": 1.0, "confidence_interval": [28.0, 36.0],
                    "dimension_scores": {}, "evidence_count": 5}
        return {"ticker": "NVDA", "scores": {}}

    with patch.object(sp_module, "get_client") as mock_gc:
        mc = AsyncMock()
        mc.__aenter__ = AsyncMock(return_value=mc)
        mc.__aexit__  = AsyncMock(return_value=False)
        mc.call_tool  = AsyncMock(side_effect=_fake)
        mock_gc.return_value = mc
        result = await agent.calculate(state)

    assert result.get("requires_approval") is True


@pytest.mark.asyncio
async def test_hitl_not_triggered_for_normal_score():
    """
    Confirm no HITL for scores in [40, 85].
    Agent omits the key when not triggered — None is falsy, accepted.
    """
    from agents.specialists import ScoringAgent
    from agents.state import build_initial_state
    import agents.specialists as sp_module

    agent = ScoringAgent()
    state = build_initial_state("NVDA", "full", "analyst")

    def _fake(tool, args):
        if tool == "get_assessment":
            return {"org_air": 72.5, "vr_score": 68.0, "hr_score": 77.0,
                    "synergy_score": 5.2, "confidence_interval": [68.5, 76.5],
                    "dimension_scores": {}, "evidence_count": 42}
        return {"ticker": "NVDA", "scores": {}}

    with patch.object(sp_module, "get_client") as mock_gc:
        mc = AsyncMock()
        mc.__aenter__ = AsyncMock(return_value=mc)
        mc.__aexit__  = AsyncMock(return_value=False)
        mc.call_tool  = AsyncMock(side_effect=_fake)
        mock_gc.return_value = mc
        result = await agent.calculate(state)

    assert not result.get("requires_approval"), (
        f"Score 72.5 should NOT trigger HITL. Got: {result.get('requires_approval')}"
    )