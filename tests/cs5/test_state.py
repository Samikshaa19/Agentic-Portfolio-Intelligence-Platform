"""
tests/cs5/test_state.py

Unit tests for Task 10.1 — agents/state.py

Tests cover:
    - DueDiligenceState fields and default values
    - operator.add reducer behaviour on messages
    - Supervisor routing logic against state fields
    - HITL gate (requires_approval + approval_status)
    - LangGraph StateGraph compatibility

No external services required — no Snowflake, no HTTP calls, no LLM.

Run:
    poetry run pytest tests/cs5/test_state.py -v
"""

import operator
import pytest
from datetime import datetime, timezone

from agents.state import AgentMessage, DueDiligenceState, build_initial_state


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def full_state() -> DueDiligenceState:
    """Clean initial state for a full assessment."""
    return build_initial_state("NVDA", "full", "analyst")


@pytest.fixture
def screening_state() -> DueDiligenceState:
    """Clean initial state for a screening assessment."""
    return build_initial_state("NVDA", "screening", "analyst")


@pytest.fixture
def sample_message() -> AgentMessage:
    return {
        "role": "assistant",
        "content": "SEC analysis complete for NVDA",
        "agent_name": "sec_analyst",
        "timestamp": datetime.now(timezone.utc),
    }


# ── Supervisor helper (mirrors agents/supervisor.py logic) ────────────────────

def _supervisor(state: DueDiligenceState) -> str:
    """
    Mirrors the routing logic in supervisor_node().
    Used here to test that state fields drive routing correctly.
    """
    if state.get("requires_approval") and state.get("approval_status") == "pending":
        return "hitl_approval"
    if not state.get("sec_analysis"):
        return "sec_analyst"
    elif not state.get("scoring_result"):
        return "scorer"
    elif not state.get("evidence_justifications"):
        return "evidence_agent"
    elif not state.get("value_creation_plan") and state.get("assessment_type") != "screening":
        return "value_creator"
    else:
        return "complete"


# ── Test classes ──────────────────────────────────────────────────────────────

class TestBuildInitialState:
    """build_initial_state() produces a correctly zeroed-out state."""

    def test_input_fields(self, full_state):
        assert full_state["company_id"] == "NVDA"
        assert full_state["assessment_type"] == "full"
        assert full_state["requested_by"] == "analyst"

    def test_messages_starts_empty(self, full_state):
        assert full_state["messages"] == []

    def test_all_agent_outputs_are_none(self, full_state):
        assert full_state["sec_analysis"] is None
        assert full_state["talent_analysis"] is None
        assert full_state["scoring_result"] is None
        assert full_state["evidence_justifications"] is None
        assert full_state["value_creation_plan"] is None

    def test_approval_fields_unset(self, full_state):
        assert full_state["requires_approval"] is False
        assert full_state["approval_reason"] is None
        assert full_state["approval_status"] is None
        assert full_state["approved_by"] is None
        assert full_state["next_agent"] is None

    def test_metadata_defaults(self, full_state):
        assert full_state["total_tokens"] == 0
        assert full_state["error"] is None
        assert full_state["completed_at"] is None
        assert isinstance(full_state["started_at"], datetime)

    def test_screening_type(self, screening_state):
        assert screening_state["assessment_type"] == "screening"


class TestMessagesReducer:
    """messages uses operator.add — new entries append, never replace."""

    def test_add_appends_not_replaces(self, sample_message):
        msg_b: AgentMessage = {
            "role": "assistant",
            "content": "Org-AI-R = 72.5",
            "agent_name": "scorer",
            "timestamp": datetime.now(timezone.utc),
        }
        result = operator.add([sample_message], [msg_b])
        assert len(result) == 2
        assert result[0]["agent_name"] == "sec_analyst"
        assert result[1]["agent_name"] == "scorer"

    def test_add_empty_list_to_existing(self, sample_message):
        result = operator.add([sample_message], [])
        assert len(result) == 1

    def test_add_to_empty_list(self, sample_message):
        result = operator.add([], [sample_message])
        assert len(result) == 1
        assert result[0]["content"] == "SEC analysis complete for NVDA"


class TestSupervisorRouting:
    """State fields drive supervisor routing in the correct priority order."""

    def test_fresh_state_routes_to_sec(self, full_state):
        assert _supervisor(full_state) == "sec_analyst"

    def test_after_sec_routes_to_scorer(self, full_state):
        state = {**full_state, "sec_analysis": {"findings": []}}
        assert _supervisor(state) == "scorer"

    def test_after_scoring_routes_to_evidence(self, full_state):
        state = {**full_state,
                 "sec_analysis": {"findings": []},
                 "scoring_result": {"org_air": 72.5}}
        assert _supervisor(state) == "evidence_agent"

    def test_after_evidence_routes_to_value(self, full_state):
        state = {**full_state,
                 "sec_analysis": {"findings": []},
                 "scoring_result": {"org_air": 72.5},
                 "evidence_justifications": {"data_infrastructure": {}}}
        assert _supervisor(state) == "value_creator"

    def test_all_outputs_filled_routes_to_complete(self, full_state):
        state = {**full_state,
                 "sec_analysis": {"findings": []},
                 "scoring_result": {"org_air": 72.5},
                 "evidence_justifications": {"data_infrastructure": {}},
                 "value_creation_plan": {"gap_analysis": {}}}
        assert _supervisor(state) == "complete"

    def test_screening_skips_value_creator(self, screening_state):
        state = {**screening_state,
                 "sec_analysis": {"findings": []},
                 "scoring_result": {"org_air": 72.5},
                 "evidence_justifications": {"data_infrastructure": {}}}
        assert _supervisor(state) == "complete"


class TestHITLGate:
    """requires_approval + approval_status form the HITL gate."""

    def test_pending_locks_workflow(self, full_state):
        state = {**full_state,
                 "requires_approval": True,
                 "approval_status": "pending"}
        assert _supervisor(state) == "hitl_approval"

    def test_pending_overrides_missing_sec(self, full_state):
        """HITL check is priority 1 — fires even before SEC analysis."""
        assert full_state["sec_analysis"] is None
        state = {**full_state,
                 "requires_approval": True,
                 "approval_status": "pending"}
        assert _supervisor(state) == "hitl_approval"

    def test_approved_unlocks_workflow(self, full_state):
        state = {**full_state,
                 "requires_approval": True,
                 "approval_status": "approved",
                 "sec_analysis": {"findings": []}}
        assert _supervisor(state) == "scorer"

    def test_requires_approval_false_does_not_trigger(self, full_state):
        state = {**full_state,
                 "requires_approval": False,
                 "approval_status": "pending"}
        assert _supervisor(state) == "sec_analyst"

    def test_requires_approval_true_but_no_status_does_not_trigger(self, full_state):
        """requires_approval=True with status=None should not trigger HITL."""
        state = {**full_state,
                 "requires_approval": True,
                 "approval_status": None}
        assert _supervisor(state) == "sec_analyst"


class TestLangGraphCompatibility:
    """DueDiligenceState is accepted by LangGraph StateGraph."""

    def test_stategraph_accepts_state(self):
        from langgraph.graph import StateGraph, END
        wf = StateGraph(DueDiligenceState)
        assert wf is not None

    def test_stategraph_can_compile(self):
        from langgraph.graph import StateGraph, END
        from langgraph.checkpoint.memory import MemorySaver

        async def dummy_node(state: DueDiligenceState) -> dict:
            return {"next_agent": "complete"}

        wf = StateGraph(DueDiligenceState)
        wf.add_node("supervisor", dummy_node)
        wf.set_entry_point("supervisor")
        wf.add_edge("supervisor", END)
        graph = wf.compile(checkpointer=MemorySaver())
        assert graph is not None