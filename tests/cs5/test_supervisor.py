"""
tests/cs5/test_supervisor.py

Unit tests for Task 10.3 — agents/supervisor.py

Tests cover:
    - supervisor_node routing priority order
    - supervisor_node HITL gate logic
    - hitl_approval_node auto-approves and sets correct fields
    - complete_node stamps completed_at and appends message
    - create_due_diligence_graph() compiles without error
    - Full graph run: normal full assessment
    - Full graph run: screening skips value_creator
    - Full graph run: HITL fires, auto-approves, workflow completes

agents/specialists.py (Member A) is mocked — these tests run without it.

Run:
    poetry run pytest tests/cs5/test_supervisor.py -v
"""

import asyncio
import sys
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

# ── Mock agents.specialists before importing supervisor ───────────────────────
# Member A hasn't written specialists.py yet. We mock it so these tests
# run independently and don't fail with ImportError.
_mock_specialists = MagicMock()
_mock_specialists.sec_agent     = MagicMock()
_mock_specialists.scoring_agent = MagicMock()
_mock_specialists.evidence_agent = MagicMock()
_mock_specialists.value_agent   = MagicMock()
sys.modules["agents.specialists"] = _mock_specialists

from agents.state import DueDiligenceState, build_initial_state
from agents.supervisor import (
    complete_node,
    create_due_diligence_graph,
    hitl_approval_node,
    supervisor_node,
)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _ts() -> datetime:
    return datetime.now(timezone.utc)


def _msg(agent: str, content: str = "done") -> dict:
    return {"role": "assistant", "content": content,
            "agent_name": agent, "timestamp": _ts()}


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def fresh() -> DueDiligenceState:
    return build_initial_state("NVDA", "full", "analyst")


@pytest.fixture
def screening() -> DueDiligenceState:
    return build_initial_state("NVDA", "screening", "analyst")


# ─────────────────────────────────────────────────────────────────────────────
# supervisor_node routing
# ─────────────────────────────────────────────────────────────────────────────

class TestSupervisorRouting:

    @pytest.mark.asyncio
    async def test_fresh_routes_to_sec(self, fresh):
        result = await supervisor_node(fresh)
        assert result["next_agent"] == "sec_analyst"

    @pytest.mark.asyncio
    async def test_after_sec_routes_to_scorer(self, fresh):
        state = {**fresh, "sec_analysis": {"findings": []}}
        result = await supervisor_node(state)
        assert result["next_agent"] == "scorer"

    @pytest.mark.asyncio
    async def test_after_scoring_routes_to_evidence(self, fresh):
        state = {**fresh, "sec_analysis": {"f": []},
                 "scoring_result": {"org_air": 72.5}}
        result = await supervisor_node(state)
        assert result["next_agent"] == "evidence_agent"

    @pytest.mark.asyncio
    async def test_after_evidence_routes_to_value(self, fresh):
        state = {**fresh, "sec_analysis": {"f": []},
                 "scoring_result": {"org_air": 72.5},
                 "evidence_justifications": {"data_infrastructure": {}}}
        result = await supervisor_node(state)
        assert result["next_agent"] == "value_creator"

    @pytest.mark.asyncio
    async def test_all_outputs_filled_routes_to_complete(self, fresh):
        state = {**fresh, "sec_analysis": {"f": []},
                 "scoring_result": {"org_air": 72.5},
                 "evidence_justifications": {"d": {}},
                 "value_creation_plan": {"gap_analysis": {}}}
        result = await supervisor_node(state)
        assert result["next_agent"] == "complete"

    @pytest.mark.asyncio
    async def test_screening_skips_value_creator(self, screening):
        state = {**screening, "sec_analysis": {"f": []},
                 "scoring_result": {"org_air": 72.5},
                 "evidence_justifications": {"d": {}}}
        result = await supervisor_node(state)
        assert result["next_agent"] == "complete"


# ─────────────────────────────────────────────────────────────────────────────
# HITL gate via supervisor_node
# ─────────────────────────────────────────────────────────────────────────────

class TestSupervisorHITLGate:

    @pytest.mark.asyncio
    async def test_pending_locks_workflow(self, fresh):
        state = {**fresh, "requires_approval": True,
                 "approval_status": "pending"}
        result = await supervisor_node(state)
        assert result["next_agent"] == "hitl_approval"

    @pytest.mark.asyncio
    async def test_hitl_check_is_priority_1(self, fresh):
        """HITL fires even when sec_analysis is still None."""
        assert fresh["sec_analysis"] is None
        state = {**fresh, "requires_approval": True,
                 "approval_status": "pending"}
        result = await supervisor_node(state)
        assert result["next_agent"] == "hitl_approval"

    @pytest.mark.asyncio
    async def test_approved_resumes_normally(self, fresh):
        state = {**fresh, "requires_approval": True,
                 "approval_status": "approved",
                 "sec_analysis": {"f": []}}
        result = await supervisor_node(state)
        assert result["next_agent"] == "scorer"

    @pytest.mark.asyncio
    async def test_requires_false_does_not_trigger(self, fresh):
        state = {**fresh, "requires_approval": False,
                 "approval_status": "pending"}
        result = await supervisor_node(state)
        assert result["next_agent"] == "sec_analyst"

    @pytest.mark.asyncio
    async def test_requires_true_but_status_none_does_not_trigger(self, fresh):
        state = {**fresh, "requires_approval": True,
                 "approval_status": None}
        result = await supervisor_node(state)
        assert result["next_agent"] == "sec_analyst"


# ─────────────────────────────────────────────────────────────────────────────
# hitl_approval_node
# ─────────────────────────────────────────────────────────────────────────────

class TestHITLApprovalNode:

    @pytest.mark.asyncio
    async def test_sets_approval_status_approved(self, fresh):
        state = {**fresh, "requires_approval": True,
                 "approval_status": "pending",
                 "approval_reason": "Score 92.1 > 85"}
        result = await hitl_approval_node(state)
        assert result["approval_status"] == "approved"

    @pytest.mark.asyncio
    async def test_sets_approved_by(self, fresh):
        state = {**fresh, "requires_approval": True,
                 "approval_status": "pending"}
        result = await hitl_approval_node(state)
        assert result["approved_by"] == "exercise_auto_approve"

    @pytest.mark.asyncio
    async def test_appends_system_message(self, fresh):
        state = {**fresh, "requires_approval": True,
                 "approval_status": "pending",
                 "approval_reason": "Score 92.1 > 85"}
        result = await hitl_approval_node(state)
        assert len(result["messages"]) == 1
        msg = result["messages"][0]
        assert msg["role"] == "system"
        assert msg["agent_name"] == "hitl"
        assert "Score 92.1" in msg["content"]

    @pytest.mark.asyncio
    async def test_does_not_change_requires_approval(self, fresh):
        """requires_approval must stay True — it is a permanent audit record."""
        state = {**fresh, "requires_approval": True,
                 "approval_status": "pending"}
        result = await hitl_approval_node(state)
        # hitl_node should NOT return requires_approval — leave it as-is
        assert "requires_approval" not in result


# ─────────────────────────────────────────────────────────────────────────────
# complete_node
# ─────────────────────────────────────────────────────────────────────────────

class TestCompleteNode:

    @pytest.mark.asyncio
    async def test_stamps_completed_at(self, fresh):
        result = await complete_node(fresh)
        assert result["completed_at"] is not None
        assert isinstance(result["completed_at"], datetime)

    @pytest.mark.asyncio
    async def test_appends_message(self, fresh):
        result = await complete_node(fresh)
        assert len(result["messages"]) == 1
        msg = result["messages"][0]
        assert msg["role"] == "assistant"
        assert msg["agent_name"] == "supervisor"
        assert "NVDA" in msg["content"]


# ─────────────────────────────────────────────────────────────────────────────
# Graph compilation
# ─────────────────────────────────────────────────────────────────────────────

class TestGraphCompilation:

    def test_create_graph_returns_compiled_graph(self):
        from langgraph.graph.state import CompiledStateGraph
        graph = create_due_diligence_graph()
        assert graph is not None
        assert isinstance(graph, CompiledStateGraph)

    def test_dd_graph_is_compiled(self):
        from agents.supervisor import dd_graph
        from langgraph.graph.state import CompiledStateGraph
        assert isinstance(dd_graph, CompiledStateGraph)


# ─────────────────────────────────────────────────────────────────────────────
# Full graph integration (nodes filled with real state mutations)
# ─────────────────────────────────────────────────────────────────────────────

class TestFullGraphRun:
    """
    End-to-end graph tests using real state mutations.
    specialists.py is still mocked — nodes are wired directly here.
    """

    def _build_graph(self, scorer_fn=None):
        """Build a complete test graph with controllable scorer behaviour."""
        from langgraph.checkpoint.memory import MemorySaver
        from langgraph.graph import END, StateGraph

        async def sec_fn(state):
            return {"sec_analysis": {"findings": []},
                    "messages": [_msg("sec_analyst", "SEC done")]}

        async def default_scorer(state):
            return {"scoring_result": {"org_air": 72.5},
                    "messages": [_msg("scorer", "Score: 72.5")]}

        async def evidence_fn(state):
            return {"evidence_justifications": {"data_infrastructure": {}},
                    "messages": [_msg("evidence_agent", "Evidence done")]}

        async def value_fn(state):
            return {"value_creation_plan": {"gap_analysis": {}},
                    "messages": [_msg("value_creator", "Value done")]}

        wf = StateGraph(DueDiligenceState)
        wf.add_node("supervisor",     supervisor_node)
        wf.add_node("sec_analyst",    sec_fn)
        wf.add_node("scorer",         scorer_fn or default_scorer)
        wf.add_node("evidence_agent", evidence_fn)
        wf.add_node("value_creator",  value_fn)
        wf.add_node("hitl_approval",  hitl_approval_node)
        wf.add_node("complete",       complete_node)

        wf.add_conditional_edges("supervisor", lambda s: s["next_agent"], {
            "sec_analyst":    "sec_analyst",
            "scorer":         "scorer",
            "evidence_agent": "evidence_agent",
            "value_creator":  "value_creator",
            "hitl_approval":  "hitl_approval",
            "complete":       "complete",
        })
        for a in ["sec_analyst", "scorer", "evidence_agent", "value_creator"]:
            wf.add_edge(a, "supervisor")
        wf.add_edge("hitl_approval", "supervisor")
        wf.add_edge("complete", END)
        wf.set_entry_point("supervisor")
        return wf.compile(checkpointer=MemorySaver())

    @pytest.mark.asyncio
    async def test_full_assessment_completes(self):
        g = self._build_graph()
        result = await g.ainvoke(
            build_initial_state("NVDA", "full"),
            {"configurable": {"thread_id": "test-full-1"}}
        )
        assert result["sec_analysis"] is not None
        assert result["scoring_result"] is not None
        assert result["evidence_justifications"] is not None
        assert result["value_creation_plan"] is not None
        assert result["completed_at"] is not None

    @pytest.mark.asyncio
    async def test_screening_skips_value_creator(self):
        g = self._build_graph()
        result = await g.ainvoke(
            build_initial_state("NVDA", "screening"),
            {"configurable": {"thread_id": "test-screen-1"}}
        )
        assert result["value_creation_plan"] is None
        assert result["completed_at"] is not None

    @pytest.mark.asyncio
    async def test_hitl_fires_and_workflow_completes(self):
        async def scorer_with_hitl(state):
            return {
                "scoring_result":   {"org_air": 92.1},
                "requires_approval": True,
                "approval_reason":  "Score 92.1 > 85",
                "approval_status":  "pending",
                "messages": [_msg("scorer", "Score 92.1 HITL required")],
            }

        mock_r = MagicMock()
        mock_r.get.return_value = None   # no human decision → timeout auto-approve
        mock_r.setex.return_value = True
        mock_r.delete.return_value = 1

        with patch("redis.from_url", return_value=mock_r), \
             patch("asyncio.sleep", new=AsyncMock(return_value=None)):
            g = self._build_graph(scorer_fn=scorer_with_hitl)
            result = await g.ainvoke(
                build_initial_state("NVDA", "full"),
                {"configurable": {"thread_id": "test-hitl-1"}}
            )

        assert result["requires_approval"] is True
        assert result["approval_status"] == "approved"
        assert result["approved_by"] == "timeout_auto_approve"
        assert result["completed_at"] is not None