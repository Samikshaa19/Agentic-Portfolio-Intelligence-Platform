"""
Task 10.3 — Supervisor with HITL (10 pts)
File: agents/supervisor.py

Contains:
    supervisor_node       — decides which agent runs next every pass
    sec_analyst_node      — thin wrapper: calls sec_agent.analyze(state)
    scorer_node           — thin wrapper: calls scoring_agent.calculate(state)
    evidence_node         — thin wrapper: calls evidence_agent.justify(state)
    value_creator_node    — thin wrapper: calls value_agent.plan(state)
    hitl_approval_node    — HITL gate: logs warning, auto-approves for exercise
    complete_node         — stamps completed_at, appends final message
    create_due_diligence_graph() — wires all 7 nodes into a compiled StateGraph
    dd_graph              — module-level compiled graph (import this in 10.4)

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FOR MEMBER A (agents/specialists.py)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
This file imports four agent objects from agents/specialists.py:
    from agents.specialists import sec_agent, scoring_agent, evidence_agent, value_agent

Each agent must expose one async method:
    sec_agent.analyze(state)      → dict with keys: sec_analysis, messages
    scoring_agent.calculate(state)→ dict with keys: scoring_result, messages
                                     + optionally: requires_approval,
                                       approval_reason, approval_status
    evidence_agent.justify(state) → dict with keys: evidence_justifications, messages
    value_agent.plan(state)       → dict with keys: value_creation_plan, messages
                                     + optionally: requires_approval,
                                       approval_reason, approval_status

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FOR MEMBER C (exercises/agentic_due_diligence.py)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Import the compiled graph:
    from agents.supervisor import dd_graph
    from agents.state import build_initial_state

    initial_state = build_initial_state("NVDA", "full", "analyst")
    config = {"configurable": {"thread_id": f"dd-NVDA-{datetime.now().isoformat()}"}}
    result = await dd_graph.ainvoke(initial_state, config)
"""

from datetime import datetime, timezone
from typing import Any, Dict

import structlog
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from agents.state import DueDiligenceState

# ── Agent objects from Task 10.2 (Member A) ───────────────────────────────────
# These are imported at module level so the graph is wired once at startup.
# Member A must create agents/specialists.py exposing these four objects.
from agents.specialists import evidence_agent, scoring_agent, sec_agent, value_agent

logger = structlog.get_logger()


# ─────────────────────────────────────────────────────────────────────────────
# supervisor_node
#
# Runs before and after every specialist. Reads the current state and returns
# {"next_agent": "<node_name>"} to tell LangGraph where to route next.
#
# Priority order matters — HITL check is always first so a pending approval
# can never be bypassed by another condition.
# ─────────────────────────────────────────────────────────────────────────────

async def supervisor_node(state: DueDiligenceState) -> Dict[str, Any]:
    """Decides which agent runs next based on what is still None in state."""

    # Priority 1 — HITL gate
    # If any agent flagged approval_status="pending", stop here until resolved.
    if state.get("requires_approval") and state.get("approval_status") == "pending":
        logger.info("supervisor_routing", next="hitl_approval",
                    reason=state.get("approval_reason"))
        return {"next_agent": "hitl_approval"}

    # Priority 2 — SEC analysis (always first specialist to run)
    if not state.get("sec_analysis"):
        logger.info("supervisor_routing", next="sec_analyst")
        return {"next_agent": "sec_analyst"}

    # Priority 3 — Scoring
    elif not state.get("scoring_result"):
        logger.info("supervisor_routing", next="scorer")
        return {"next_agent": "scorer"}

    # Priority 4 — Evidence justifications
    elif not state.get("evidence_justifications"):
        logger.info("supervisor_routing", next="evidence_agent")
        return {"next_agent": "evidence_agent"}

    # Priority 5 — Value creation (skipped for screening assessments)
    elif (not state.get("value_creation_plan")
          and state["assessment_type"] != "screening"):
        logger.info("supervisor_routing", next="value_creator")
        return {"next_agent": "value_creator"}

    # All outputs filled — workflow complete
    else:
        logger.info("supervisor_routing", next="complete",
                    company_id=state["company_id"])
        return {"next_agent": "complete"}


# ─────────────────────────────────────────────────────────────────────────────
# Specialist node wrappers
#
# These are thin pass-through functions. Their only job is to call the
# corresponding agent object and return its result dict to LangGraph.
# All business logic lives in agents/specialists.py (Member A).
# ─────────────────────────────────────────────────────────────────────────────

async def sec_analyst_node(state: DueDiligenceState) -> Dict[str, Any]:
    """Calls sec_agent.analyze(). Writes sec_analysis + appends message."""
    return await sec_agent.analyze(state)


async def scorer_node(state: DueDiligenceState) -> Dict[str, Any]:
    """
    Calls scoring_agent.calculate(). Writes scoring_result + appends message.
    May also set requires_approval=True and approval_status='pending'
    if org_air > 85 or org_air < 40.
    """
    return await scoring_agent.calculate(state)


async def evidence_node(state: DueDiligenceState) -> Dict[str, Any]:
    """Calls evidence_agent.justify(). Writes evidence_justifications + appends message."""
    return await evidence_agent.justify(state)


async def value_creator_node(state: DueDiligenceState) -> Dict[str, Any]:
    """
    Calls value_agent.plan(). Writes value_creation_plan + appends message.
    May also set requires_approval=True and approval_status='pending'
    if projected_ebitda_pct > 5.0.
    """
    return await value_agent.plan(state)


# ─────────────────────────────────────────────────────────────────────────────
# hitl_approval_node
#
# The HITL gate. In production this would send a Slack/email notification
# and the graph would genuinely pause until a human responds via webhook.
#
# For the exercise: auto-approve after logging a warning.
#
# Note: requires_approval stays True forever — it is a permanent audit record
# that this workflow needed human review. Only approval_status changes
# from "pending" to "approved". The supervisor's check is the combination
# of both fields, so once status="approved" the gate opens and normal
# routing resumes.
# ─────────────────────────────────────────────────────────────────────────────

async def hitl_approval_node(state: DueDiligenceState) -> Dict[str, Any]:
    """
    Human-in-the-loop approval gate.

    Exercise behaviour: logs a warning and auto-approves immediately.
    Production behaviour: send notification, pause, resume on webhook.
    """
    logger.warning(
        "hitl_approval_required",
        company_id=state["company_id"],
        reason=state.get("approval_reason"),
    )

    # Exercise: auto-approve after logging
    # Production: POST to Slack → wait for webhook → resume from checkpoint
    return {
        "approval_status": "approved",
        "approved_by":     "exercise_auto_approve",
        "messages": [{
            "role":       "system",
            "content":    f"HITL approval granted: {state.get('approval_reason')}",
            "agent_name": "hitl",
            "timestamp":  datetime.now(timezone.utc),
        }],
    }


# ─────────────────────────────────────────────────────────────────────────────
# complete_node
#
# Final node. Stamps completed_at and appends a summary message.
# Routes to END via a fixed edge — the graph terminates after this.
# ─────────────────────────────────────────────────────────────────────────────

async def complete_node(state: DueDiligenceState) -> Dict[str, Any]:
    """Stamps the workflow as done and appends a final summary message."""
    logger.info("workflow_complete", company_id=state["company_id"])
    return {
        "completed_at": datetime.now(timezone.utc),
        "messages": [{
            "role":       "assistant",
            "content":    f"Due diligence complete for {state['company_id']}",
            "agent_name": "supervisor",
            "timestamp":  datetime.now(timezone.utc),
        }],
    }


# ─────────────────────────────────────────────────────────────────────────────
# create_due_diligence_graph
#
# Wires all 7 nodes into a compiled LangGraph StateGraph.
#
# Graph topology:
#
#   [START] → supervisor
#
#   supervisor → (conditional on next_agent) →
#       sec_analyst   → supervisor
#       scorer        → supervisor
#       evidence_agent→ supervisor
#       value_creator → supervisor
#       hitl_approval → supervisor
#       complete      → [END]
#
# MemorySaver checkpointer stores the full state between node executions.
# This is what enables HITL pause/resume — the state is persisted and
# the graph can be resumed from a checkpoint after human approval.
# ─────────────────────────────────────────────────────────────────────────────

def create_due_diligence_graph():
    """
    Build and compile the due diligence StateGraph.

    Returns:
        A compiled LangGraph graph ready for ainvoke() calls.
    """
    workflow = StateGraph(DueDiligenceState)

    # Register all 7 nodes
    workflow.add_node("supervisor",     supervisor_node)
    workflow.add_node("sec_analyst",    sec_analyst_node)
    workflow.add_node("scorer",         scorer_node)
    workflow.add_node("evidence_agent", evidence_node)
    workflow.add_node("value_creator",  value_creator_node)
    workflow.add_node("hitl_approval",  hitl_approval_node)
    workflow.add_node("complete",       complete_node)

    # Conditional routing from supervisor — reads state["next_agent"]
    workflow.add_conditional_edges(
        "supervisor",
        lambda s: s["next_agent"],
        {
            "sec_analyst":    "sec_analyst",
            "scorer":         "scorer",
            "evidence_agent": "evidence_agent",
            "value_creator":  "value_creator",
            "hitl_approval":  "hitl_approval",
            "complete":       "complete",
        },
    )

    # Every specialist returns to supervisor after completing its work
    for agent in ["sec_analyst", "scorer", "evidence_agent", "value_creator"]:
        workflow.add_edge(agent, "supervisor")

    # HITL returns to supervisor — which will now see approval_status="approved"
    # and route normally (the HITL gate will not fire again)
    workflow.add_edge("hitl_approval", "supervisor")

    # complete is terminal
    workflow.add_edge("complete", END)

    workflow.set_entry_point("supervisor")

    # MemorySaver checkpointer — enables HITL pause/resume in production
    return workflow.compile(checkpointer=MemorySaver())


# ── Module-level compiled graph ───────────────────────────────────────────────
# Import this in exercises/agentic_due_diligence.py:
#   from agents.supervisor import dd_graph
dd_graph = create_due_diligence_graph()