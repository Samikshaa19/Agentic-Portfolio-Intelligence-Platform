"""
tests/cs5/test_mem0_memory.py

Tests for Mem0 Semantic Memory bonus task.

Run with:
    pytest tests/cs5/test_mem0_memory.py -v

Tests verify:
  1. agents/memory.py is importable
  2. store_assessment_memory() calls mem0 Memory.add()
  3. recall_prior_assessments() calls mem0 Memory.search()
  4. format_memories_for_agent() formats correctly
  5. Memory failures never crash the workflow
  6. supervisor_node injects memories on first pass only
  7. complete_node calls store_assessment_memory
  8. mem0_recalled flag prevents double-injection
  9. Works gracefully when mem0 is not installed
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from datetime import datetime, timezone


# ── Helpers ────────────────────────────────────────────────────────────────────

def make_completed_state(company_id="NVDA"):
    return {
        "company_id":      company_id,
        "assessment_type": "full",
        "requested_by":    "analyst",
        "messages":        [],
        "sec_analysis":    {"ai_mentions_count": 15, "findings": []},
        "scoring_result":  {"org_air": 78.5, "vr_score": 82.0, "hr_score": 75.0,
                            "synergy_score": 6.5},
        "evidence_justifications": {"justifications": {}},
        "value_creation_plan":     {"gap_analysis": {"priority_gaps": ["talent", "governance"]}},
        "requires_approval": False,
        "approval_reason":   None,
        "approval_status":   None,
        "approved_by":       None,
        "mem0_recalled":     True,
        "next_agent":        "complete",
        "started_at":        datetime.now(timezone.utc),
        "completed_at":      None,
        "total_tokens":      0,
        "error":             None,
        "talent_analysis":   None,
    }


def make_initial_state(company_id="NVDA"):
    state = make_completed_state(company_id)
    state.update({
        "sec_analysis":            None,
        "scoring_result":          None,
        "evidence_justifications": None,
        "value_creation_plan":     None,
        "mem0_recalled":           False,
        "next_agent":              None,
    })
    return state


# ── 1. Importability ───────────────────────────────────────────────────────────

def test_memory_module_importable():
    from agents.memory import (
        store_assessment_memory,
        recall_prior_assessments,
        format_memories_for_agent,
        MEM0_AVAILABLE,
    )
    assert callable(store_assessment_memory)
    assert callable(recall_prior_assessments)
    assert callable(format_memories_for_agent)
    assert isinstance(MEM0_AVAILABLE, bool)


# ── 2. store_assessment_memory calls Memory.add ────────────────────────────────

def test_store_calls_memory_add():
    """store_assessment_memory() calls _memory.add() with company_id as user_id."""
    mock_mem = MagicMock()
    mock_mem.add = MagicMock()

    with patch("agents.memory._memory", mock_mem), \
         patch("agents.memory.MEM0_AVAILABLE", True):
        from agents.memory import store_assessment_memory
        store_assessment_memory("NVDA", make_completed_state("NVDA"))

    mock_mem.add.assert_called_once()
    call_args = mock_mem.add.call_args
    # First positional arg is the memory text
    memory_text = call_args[0][0]
    assert "NVDA" in memory_text
    assert "78.5" in memory_text or "org_air" in memory_text.lower() or "78" in memory_text
    # user_id should be the company ticker
    assert call_args[1].get("user_id") == "NVDA" or call_args[0][1] == "NVDA"


def test_store_includes_hitl_status():
    """Stored memory mentions HITL status."""
    mock_mem = MagicMock()
    state = make_completed_state("JPM")
    state["requires_approval"] = True
    state["approval_status"]   = "approved"

    with patch("agents.memory._memory", mock_mem), \
         patch("agents.memory.MEM0_AVAILABLE", True):
        from agents.memory import store_assessment_memory
        store_assessment_memory("JPM", state)

    memory_text = mock_mem.add.call_args[0][0]
    assert "True" in memory_text or "hitl" in memory_text.lower()


# ── 3. recall_prior_assessments calls Memory.search ───────────────────────────

def test_recall_calls_memory_search():
    """recall_prior_assessments() calls _memory.search() with correct user_id."""
    mock_mem = MagicMock()
    mock_mem.search = MagicMock(return_value={"results": [
        {"memory": "Prior assessment: Org-AI-R=72.5"}
    ]})

    with patch("agents.memory._memory", mock_mem), \
         patch("agents.memory.MEM0_AVAILABLE", True):
        from agents.memory import recall_prior_assessments
        results = recall_prior_assessments("NVDA")

    mock_mem.search.assert_called_once()
    call_kwargs = mock_mem.search.call_args[1]
    assert call_kwargs.get("user_id") == "NVDA"
    assert len(results) == 1


def test_recall_returns_empty_when_no_memories():
    """recall returns empty list when search returns nothing."""
    mock_mem = MagicMock()
    mock_mem.search = MagicMock(return_value={"results": []})

    with patch("agents.memory._memory", mock_mem), \
         patch("agents.memory.MEM0_AVAILABLE", True):
        from agents.memory import recall_prior_assessments
        results = recall_prior_assessments("UNKNOWN")

    assert results == []


# ── 4. format_memories_for_agent ──────────────────────────────────────────────

def test_format_returns_none_for_empty():
    from agents.memory import format_memories_for_agent
    assert format_memories_for_agent([]) is None


def test_format_returns_string_with_memories():
    from agents.memory import format_memories_for_agent
    memories = [
        {"memory": "Org-AI-R=72.5, HITL=False"},
        {"memory": "Org-AI-R=78.1, HITL=True"},
    ]
    result = format_memories_for_agent(memories)
    assert isinstance(result, str)
    assert "72.5" in result
    assert "78.1" in result
    assert "[1]" in result
    assert "[2]" in result


# ── 5. Memory failures never crash the workflow ────────────────────────────────

def test_store_failure_does_not_raise():
    """If mem0 throws, store_assessment_memory swallows the error."""
    mock_mem = MagicMock()
    mock_mem.add = MagicMock(side_effect=RuntimeError("mem0 unavailable"))

    with patch("agents.memory._memory", mock_mem), \
         patch("agents.memory.MEM0_AVAILABLE", True):
        from agents.memory import store_assessment_memory
        # Should NOT raise
        store_assessment_memory("NVDA", make_completed_state())


def test_recall_failure_returns_empty():
    """If mem0 throws on search, recall returns empty list."""
    mock_mem = MagicMock()
    mock_mem.search = MagicMock(side_effect=RuntimeError("mem0 unavailable"))

    with patch("agents.memory._memory", mock_mem), \
         patch("agents.memory.MEM0_AVAILABLE", True):
        from agents.memory import recall_prior_assessments
        result = recall_prior_assessments("NVDA")

    assert result == []


def test_graceful_when_mem0_not_installed():
    """When MEM0_AVAILABLE=False, store and recall are no-ops."""
    with patch("agents.memory.MEM0_AVAILABLE", False), \
         patch("agents.memory._memory", None):
        from agents.memory import store_assessment_memory, recall_prior_assessments
        # Neither should raise
        store_assessment_memory("NVDA", make_completed_state())
        result = recall_prior_assessments("NVDA")
        assert result == []


# ── 6. supervisor_node injects memories on first pass only ────────────────────

# ── 6. supervisor_node injects memories on first pass only ────────────────────

@pytest.mark.asyncio
async def test_supervisor_injects_memory_on_first_pass():
    """supervisor_node adds a memory message when mem0_recalled=False."""
    supervisor_module = _load_supervisor_module()

    mock_memories = [{"memory": "Prior: Org-AI-R=72.5"}]
    with patch.object(supervisor_module, "recall_prior_assessments",
                      return_value=mock_memories), \
         patch.object(supervisor_module, "store_assessment_memory"), \
         patch.object(supervisor_module, "format_memories_for_agent",
                      return_value="Prior assessments recalled:\n  [1] Prior: Org-AI-R=72.5"):

        result = await supervisor_module.supervisor_node(make_initial_state("NVDA"))

    assert "messages" in result
    assert result["messages"][0]["agent_name"] == "mem0"
    assert "Prior" in result["messages"][0]["content"]
    assert result.get("mem0_recalled") is True


def _load_supervisor_module():
    """Load agents.supervisor with all heavy deps stubbed out."""
    import sys
    from types import ModuleType

    # Build a StateGraph stub whose instances support all chained calls
    class _FakeWorkflow:
        def add_node(self, *a, **kw): return self
        def add_edge(self, *a, **kw): return self
        def add_conditional_edges(self, *a, **kw): return self
        def set_entry_point(self, *a, **kw): return self
        def compile(self, *a, **kw): return MagicMock()

    class _FakeStateGraph:
        def __init__(self, *a, **kw): pass
        def __new__(cls, *a, **kw): return _FakeWorkflow()

    for mod, attrs in [
        ("langgraph",                   {}),
        ("langgraph.checkpoint",        {}),
        ("langgraph.checkpoint.memory", {"MemorySaver": MagicMock}),
        ("langgraph.graph",             {"StateGraph": _FakeStateGraph, "END": "END"}),
    ]:
        m = sys.modules.get(mod) or ModuleType(mod)
        for k, v in attrs.items():
            setattr(m, k, v)
        sys.modules[mod] = m

    for mod, attrs in [
        ("agents.specialists", {
            "sec_agent":     MagicMock(),
            "scoring_agent": MagicMock(),
            "evidence_agent":MagicMock(),
            "value_agent":   MagicMock(),
        }),
    ]:
        if mod not in sys.modules:
            m = ModuleType(mod)
            for k, v in attrs.items():
                setattr(m, k, v)
            sys.modules[mod] = m

    if "observability" not in sys.modules:
        sys.modules["observability"] = ModuleType("observability")
    if "observability.metrics" not in sys.modules:
        m = ModuleType("observability.metrics")
        m.track_agent = MagicMock(return_value=MagicMock(
            __aenter__=AsyncMock(return_value=None),
            __aexit__=AsyncMock(return_value=None),
        ))
        sys.modules["observability.metrics"] = m

    # Force reload so stubs take effect
    if "agents.supervisor" in sys.modules:
        del sys.modules["agents.supervisor"]

    import agents.supervisor as supervisor_mod
    return supervisor_mod


@pytest.mark.asyncio
async def test_supervisor_skips_memory_on_subsequent_passes():
    """supervisor_node does NOT reinject when mem0_recalled=True."""
    supervisor_module = _load_supervisor_module()

    with patch.object(supervisor_module, "recall_prior_assessments") as mock_recall, \
         patch.object(supervisor_module, "store_assessment_memory"):

        state = make_initial_state("NVDA")
        state["mem0_recalled"] = True
        result = await supervisor_module.supervisor_node(state)

    mock_recall.assert_not_called()
    assert result.get("messages", []) == []


@pytest.mark.asyncio
async def test_supervisor_still_routes_correctly_with_no_memories():
    """supervisor_node routes to sec_analyst even when no prior memories exist."""
    supervisor_module = _load_supervisor_module()

    with patch.object(supervisor_module, "recall_prior_assessments", return_value=[]), \
         patch.object(supervisor_module, "store_assessment_memory"):

        state = make_initial_state("NVDA")
        result = await supervisor_module.supervisor_node(state)

    assert result["next_agent"] == "sec_analyst"


# ── 7. complete_node calls store_assessment_memory ────────────────────────────

@pytest.mark.asyncio
async def test_complete_node_stores_memory():
    """complete_node calls store_assessment_memory with the final state."""
    supervisor_module = _load_supervisor_module()

    with patch.object(supervisor_module, "store_assessment_memory") as mock_store:
        state = make_completed_state("NVDA")
        await supervisor_module.complete_node(state)

    mock_store.assert_called_once_with("NVDA", state)


@pytest.mark.asyncio
async def test_complete_node_returns_completed_at():
    """complete_node always sets completed_at regardless of memory outcome."""
    supervisor_module = _load_supervisor_module()

    with patch.object(supervisor_module, "store_assessment_memory"):
        state = make_completed_state("NVDA")
        result = await supervisor_module.complete_node(state)

    assert "completed_at" in result
    assert result["completed_at"] is not None


# ── 8. mem0_recalled in state ─────────────────────────────────────────────────

def test_build_initial_state_has_mem0_recalled():
    """build_initial_state() initialises mem0_recalled=False."""
    from agents.state import build_initial_state
    state = build_initial_state("NVDA")
    assert "mem0_recalled" in state
    assert state["mem0_recalled"] is False