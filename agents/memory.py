"""
agents/memory.py

Mem0 Semantic Memory — Bonus Task (+5 pts)

Provides long-term, cross-session memory for the due diligence agents.
Unlike LangGraph's MemorySaver (which only persists state within a single
run), Mem0 remembers findings *across* runs — so if NVDA was assessed last
week, the agents recall that context before starting a new workflow.

Usage:
    from agents.memory import store_assessment_memory, recall_prior_assessments

    # After workflow completes — in complete_node
    store_assessment_memory(company_id, state)

    # Before routing starts — in supervisor_node
    memories = recall_prior_assessments(company_id)
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
import structlog

logger = structlog.get_logger()

# ── Mem0 initialisation ────────────────────────────────────────────────────────
# Uses in-memory vector store by default (no external DB needed for the exercise).
# In production, configure with Qdrant/Pinecone via Memory(config={...}).

try:
    from mem0 import Memory
    _memory = Memory()
    MEM0_AVAILABLE = True
    logger.info("mem0_initialized", backend="in-memory")
except ImportError:
    _memory = None
    MEM0_AVAILABLE = False
    logger.warning("mem0_not_installed",
                   hint="Run: pip install mem0ai",
                   fallback="Memory features disabled — workflow still functional")


# ── Public API ─────────────────────────────────────────────────────────────────

def store_assessment_memory(company_id: str, state: Dict[str, Any]) -> None:
    """
    Persist key findings from a completed due diligence workflow.

    Called from complete_node after every successful run so the next
    workflow for the same company has historical context.

    Args:
        company_id: Company ticker (e.g. "NVDA").
        state:      Completed DueDiligenceState with all agent outputs.
    """
    if not MEM0_AVAILABLE or _memory is None:
        return

    try:
        # Build a structured memory string from the workflow outputs
        scoring = state.get("scoring_result") or {}
        org_air = scoring.get("org_air", "unknown")
        vr      = scoring.get("vr_score", "unknown")
        hr      = scoring.get("hr_score", "unknown")

        hitl_triggered = state.get("requires_approval", False)
        hitl_status    = state.get("approval_status", "n/a")
        assessment_type = state.get("assessment_type", "full")

        # Capture gap dimensions from value creation plan if available
        gaps: List[str] = []
        vc_plan = state.get("value_creation_plan") or {}
        gap_data = vc_plan.get("gap_analysis") or {}
        if isinstance(gap_data, dict):
            gaps = gap_data.get("priority_gaps", [])[:3]  # top 3 gaps only

        # Capture evidence count from SEC analysis
        sec = state.get("sec_analysis") or {}
        ai_mentions = sec.get("ai_mentions_count", 0)

        memory_text = (
            f"Due diligence ({assessment_type}) for {company_id}: "
            f"Org-AI-R={org_air}, V^R={vr}, H^R={hr}. "
            f"HITL triggered={hitl_triggered} (status={hitl_status}). "
            f"SEC AI mentions={ai_mentions}. "
            f"Top gaps={gaps}. "
            f"Completed={state.get('completed_at', 'unknown')}."
        )

        _memory.add(memory_text, user_id=company_id)
        logger.info("mem0_memory_stored", company_id=company_id,
                    org_air=org_air, hitl=hitl_triggered)

    except Exception as e:
        # Memory storage failure must never break the workflow
        logger.warning("mem0_store_failed", company_id=company_id, error=str(e))


def recall_prior_assessments(company_id: str) -> List[Dict[str, Any]]:
    """
    Retrieve past due diligence findings for a company.

    Called at the start of supervisor_node so agents have context from
    previous runs. Returns an empty list if no memories exist or if
    Mem0 is not available.

    Args:
        company_id: Company ticker (e.g. "NVDA").

    Returns:
        List of memory dicts, each with at least a "memory" text field.
    """
    if not MEM0_AVAILABLE or _memory is None:
        return []

    try:
        results = _memory.search(
            query=f"due diligence assessment {company_id}",
            user_id=company_id,
            limit=5,
        )
        memories = results.get("results", results) if isinstance(results, dict) else results
        logger.info("mem0_memories_recalled", company_id=company_id,
                    count=len(memories))
        return memories

    except Exception as e:
        logger.warning("mem0_recall_failed", company_id=company_id, error=str(e))
        return []


def format_memories_for_agent(memories: List[Dict[str, Any]]) -> Optional[str]:
    """
    Format recalled memories into a human-readable string for injection
    into the agent message log.

    Returns None if no memories exist.
    """
    if not memories:
        return None

    lines = ["Prior assessments recalled from memory:"]
    for i, mem in enumerate(memories, 1):
        text = mem.get("memory", mem.get("text", str(mem)))
        lines.append(f"  [{i}] {text}")
    return "\n".join(lines)