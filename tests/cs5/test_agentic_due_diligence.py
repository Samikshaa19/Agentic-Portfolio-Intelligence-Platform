"""
tests/cs5/test_agentic_due_diligence.py

Unit tests for Task 10.4 — exercises/agentic_due_diligence.py

Tests verify:
    - run_due_diligence() calls dd_graph.ainvoke() with the correct state
    - initial state has all required fields at correct defaults
    - thread_id is unique per call (contains company_id)
    - assessment_type is passed through correctly
    - result is returned as-is from dd_graph

NOTE: These are unit tests — dd_graph is mocked.
The integration test (real run with real MCP tools and specialists)
can only run after Member A completes agents/specialists.py and mcp/server.py.

Run:
    poetry run pytest tests/cs5/test_agentic_due_diligence.py -v
"""

import sys
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# ── Mock agents.specialists before any import ─────────────────────────────────
_mock_specialists = MagicMock()
for _a in ["sec_agent", "scoring_agent", "evidence_agent", "value_agent"]:
    setattr(_mock_specialists, _a, MagicMock())
sys.modules["agents.specialists"] = _mock_specialists

# ── Import module under test after mocking ────────────────────────────────────
import exercises.agentic_due_diligence as _mod
from agents.state import DueDiligenceState


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_result(org_air: float = 72.5, hitl: bool = False) -> DueDiligenceState:
    """Build a realistic completed state to return from the mocked graph."""
    return {
        "company_id":              "NVDA",
        "assessment_type":         "full",
        "requested_by":            "analyst",
        "messages":                [],
        "sec_analysis":            {"findings": []},
        "talent_analysis":         None,
        "scoring_result":          {"org_air": org_air},
        "evidence_justifications": {"data_infrastructure": {}},
        "value_creation_plan":     {"gap_analysis": {}},
        "next_agent":              "complete",
        "requires_approval":       hitl,
        "approval_reason":         f"Score {org_air} > 85" if hitl else None,
        "approval_status":         "approved" if hitl else None,
        "approved_by":             "exercise_auto_approve" if hitl else None,
        "started_at":              datetime.now(timezone.utc),
        "completed_at":            datetime.now(timezone.utc),
        "total_tokens":            0,
        "error":                   None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# run_due_diligence()
# ─────────────────────────────────────────────────────────────────────────────

class TestRunDueDiligence:

    @pytest.mark.asyncio
    async def test_calls_graph_ainvoke(self):
        """run_due_diligence must call dd_graph.ainvoke exactly once."""
        with patch.object(_mod, "dd_graph") as mock_graph:
            mock_graph.ainvoke = AsyncMock(return_value=_make_result())
            await _mod.run_due_diligence("NVDA", "full")
        mock_graph.ainvoke.assert_called_once()

    @pytest.mark.asyncio
    async def test_returns_graph_result(self):
        """Result returned must be exactly what ainvoke returns."""
        expected = _make_result(72.5)
        with patch.object(_mod, "dd_graph") as mock_graph:
            mock_graph.ainvoke = AsyncMock(return_value=expected)
            result = await _mod.run_due_diligence("NVDA", "full")
        assert result is expected

    @pytest.mark.asyncio
    async def test_initial_state_company_id(self):
        """company_id in initial state must match the argument."""
        with patch.object(_mod, "dd_graph") as mock_graph:
            mock_graph.ainvoke = AsyncMock(return_value=_make_result())
            await _mod.run_due_diligence("JPM", "full")
        state_passed = mock_graph.ainvoke.call_args[0][0]
        assert state_passed["company_id"] == "JPM"

    @pytest.mark.asyncio
    async def test_initial_state_assessment_type(self):
        """assessment_type in initial state must match the argument."""
        with patch.object(_mod, "dd_graph") as mock_graph:
            mock_graph.ainvoke = AsyncMock(return_value=_make_result())
            await _mod.run_due_diligence("NVDA", "screening")
        state_passed = mock_graph.ainvoke.call_args[0][0]
        assert state_passed["assessment_type"] == "screening"

    @pytest.mark.asyncio
    async def test_initial_state_defaults(self):
        """All output fields must start as None, approval fields unset."""
        with patch.object(_mod, "dd_graph") as mock_graph:
            mock_graph.ainvoke = AsyncMock(return_value=_make_result())
            await _mod.run_due_diligence("NVDA", "full")
        s = mock_graph.ainvoke.call_args[0][0]
        assert s["messages"]                == []
        assert s["sec_analysis"]            is None
        assert s["scoring_result"]          is None
        assert s["evidence_justifications"] is None
        assert s["value_creation_plan"]     is None
        assert s["requires_approval"]       is False
        assert s["approval_status"]         is None
        assert s["total_tokens"]            == 0
        assert s["error"]                   is None
        assert s["completed_at"]            is None
        assert isinstance(s["started_at"], datetime)

    @pytest.mark.asyncio
    async def test_thread_id_contains_company_id(self):
        """thread_id must include the company_id so runs are identifiable."""
        with patch.object(_mod, "dd_graph") as mock_graph:
            mock_graph.ainvoke = AsyncMock(return_value=_make_result())
            await _mod.run_due_diligence("NVDA", "full")
        config_passed = mock_graph.ainvoke.call_args[0][1]
        thread_id = config_passed["configurable"]["thread_id"]
        assert "NVDA" in thread_id

    @pytest.mark.asyncio
    async def test_thread_id_is_unique_per_call(self):
        """Two calls must produce different thread_ids (avoids checkpoint collision)."""
        with patch.object(_mod, "dd_graph") as mock_graph:
            mock_graph.ainvoke = AsyncMock(return_value=_make_result())
            await _mod.run_due_diligence("NVDA", "full")
            await _mod.run_due_diligence("NVDA", "full")
        calls = mock_graph.ainvoke.call_args_list
        id1 = calls[0][0][1]["configurable"]["thread_id"]
        id2 = calls[1][0][1]["configurable"]["thread_id"]
        assert id1 != id2

    @pytest.mark.asyncio
    async def test_default_assessment_type_is_full(self):
        """assessment_type defaults to 'full' when not specified."""
        with patch.object(_mod, "dd_graph") as mock_graph:
            mock_graph.ainvoke = AsyncMock(return_value=_make_result())
            await _mod.run_due_diligence("NVDA")
        s = mock_graph.ainvoke.call_args[0][0]
        assert s["assessment_type"] == "full"

    @pytest.mark.asyncio
    async def test_hitl_result_returned_correctly(self):
        """If graph returns requires_approval=True, result passes it through."""
        expected = _make_result(org_air=92.1, hitl=True)
        with patch.object(_mod, "dd_graph") as mock_graph:
            mock_graph.ainvoke = AsyncMock(return_value=expected)
            result = await _mod.run_due_diligence("NVDA", "full")
        assert result["requires_approval"] is True
        assert result["approval_status"] == "approved"
        assert result["approved_by"] == "exercise_auto_approve"