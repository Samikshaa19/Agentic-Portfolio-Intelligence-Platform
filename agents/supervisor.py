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
from observability.metrics import track_agent
# ── Agent objects from Task 10.2 (Member A) ───────────────────────────────────
# These are imported at module level so the graph is wired once at startup.
# Member A must create agents/specialists.py exposing these four objects.
from agents.specialists import evidence_agent, scoring_agent, sec_agent, value_agent

# ── Mem0 Semantic Memory (Bonus) ───────────────────────────────────────────────
from agents.memory import (
    store_assessment_memory,
    recall_prior_assessments,
    format_memories_for_agent,
)

logger = structlog.get_logger()


# ─────────────────────────────────────────────────────────────────────────────
# supervisor_node
#
# Runs before and after every specialist. Reads the current state and returns
# {"next_agent": "<node_name>"} to tell LangGraph where to route next.
#
# Mem0 hook: on the very first pass (before any agent has run), recall prior
# assessments for this company and inject them as a system message so all
# subsequent agents have historical context.
# ─────────────────────────────────────────────────────────────────────────────

async def supervisor_node(state: DueDiligenceState) -> Dict[str, Any]:
    """Decides which agent runs next based on what is still None in state."""

    # ── Mem0: recall prior memories on first pass only ─────────────────────
    # "First pass" = no agent has run yet (sec_analysis is still None) AND
    # no memory message has been injected yet (avoids re-injecting on loop).
    updates: Dict[str, Any] = {}

    if not state.get("sec_analysis") and not state.get("mem0_recalled"):
        company_id = state["company_id"]
        memories = recall_prior_assessments(company_id)
        memory_text = format_memories_for_agent(memories)

        if memory_text:
            logger.info("mem0_context_injected", company_id=company_id,
                        memory_count=len(memories))
            updates["messages"] = [{
                "role":       "system",
                "content":    memory_text,
                "agent_name": "mem0",
                "timestamp":  datetime.now(timezone.utc),
            }]
        else:
            logger.info("mem0_no_prior_context", company_id=company_id)

        # Mark as recalled so we don't re-inject on every supervisor pass
        updates["mem0_recalled"] = True

    # Priority 1 — HITL gate
    # If any agent flagged approval_status="pending", stop here until resolved.
    if state.get("requires_approval") and state.get("approval_status") == "pending":
        logger.info("supervisor_routing", next="hitl_approval",
                    reason=state.get("approval_reason"))
        return {**updates, "next_agent": "hitl_approval"}

    # Priority 2 — SEC analysis (always first specialist to run)
    if not state.get("sec_analysis"):
        logger.info("supervisor_routing", next="sec_analyst")
        return {**updates, "next_agent": "sec_analyst"}

    # Priority 3 — Scoring
    elif not state.get("scoring_result"):
        logger.info("supervisor_routing", next="scorer")
        return {**updates, "next_agent": "scorer"}

    # Priority 4 — Evidence justifications
    elif not state.get("evidence_justifications"):
        logger.info("supervisor_routing", next="evidence_agent")
        return {**updates, "next_agent": "evidence_agent"}

    # Priority 5 — Value creation (skipped for screening assessments)
    elif (not state.get("value_creation_plan")
          and state["assessment_type"] == "full"):
        logger.info("supervisor_routing", next="value_creator")
        return {**updates, "next_agent": "value_creator"}

    # All outputs filled — workflow complete
    else:
        logger.info("supervisor_routing", next="complete",
                    company_id=state["company_id"])
        return {**updates, "next_agent": "complete"}


# ─────────────────────────────────────────────────────────────────────────────
# Specialist node wrappers
#
# These are thin pass-through functions. Their only job is to call the
# corresponding agent object and return its result dict to LangGraph.
# All business logic lives in agents/specialists.py (Member A).
# ─────────────────────────────────────────────────────────────────────────────

async def sec_analyst_node(state):
    async with track_agent("sec_analyst"):
        return await sec_agent.analyze(state)


async def scorer_node(state):
    async with track_agent("scorer"):
        return await scoring_agent.calculate(state)


async def evidence_node(state):
    async with track_agent("evidence_agent"):
        return await evidence_agent.justify(state)


async def value_creator_node(state):
    async with track_agent("value_creator"):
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

    Writes a pending key to Redis, then polls every 5 s (max 5 min) for a
    human decision written by the Streamlit UI.  Falls back to auto-approve
    on timeout so the workflow always completes.

    Redis keys:
        hitl:pending:{company_id}  — JSON payload visible to Streamlit UI
        hitl:decision:{company_id} — written by Streamlit Approve/Reject button
    """
    import asyncio
    import json
    import os

    import redis as _redis

    company_id = state["company_id"]
    reason     = state.get("approval_reason", "Score outside normal range")

    redis_url   = os.environ.get("REDIS_URL", "redis://redis:6379")
    r           = _redis.from_url(redis_url, decode_responses=True,
                                  socket_connect_timeout=3, socket_timeout=3)

    pending_key  = f"hitl:pending:{company_id}"
    decision_key = f"hitl:decision:{company_id}"

    # Publish the pending request (TTL = 6 min — outlives the 5-min poll window)
    r.setex(pending_key, 360, json.dumps({
        "company_id": company_id,
        "reason":     reason,
        "timestamp":  datetime.now(timezone.utc).isoformat(),
    }))
    r.delete(decision_key)   # clear any stale decision from a prior run

    logger.warning("hitl_waiting_for_human", company_id=company_id, reason=reason)

    # Poll every 5 s, maximum 60 iterations = 5 minutes
    decision   = "approved"
    decided_by = "timeout_auto_approve"

    for _ in range(60):
        await asyncio.sleep(5)
        raw = r.get(decision_key)
        if raw:
            data       = json.loads(raw)
            decision   = data.get("decision", "approved")
            decided_by = data.get("decided_by", "human_ui")
            r.delete(decision_key)
            r.delete(pending_key)
            logger.info("hitl_decision_received",
                        company_id=company_id, decision=decision)
            break
    else:
        r.delete(pending_key)
        logger.warning("hitl_timeout_auto_approved", company_id=company_id)

    return {
        "approval_status": decision,
        "approved_by":     decided_by,
        "messages": [{
            "role":       "system",
            "content":    f"HITL {decision} by {decided_by}: {reason}",
            "agent_name": "hitl",
            "timestamp":  datetime.now(timezone.utc),
        }],
    }


# ─────────────────────────────────────────────────────────────────────────────
# complete_node
#
# Mem0 hook: store the completed workflow findings in long-term memory
# so future runs for the same company have historical context.
# ─────────────────────────────────────────────────────────────────────────────

async def complete_node(state: DueDiligenceState) -> Dict[str, Any]:
    """
    Stamps the workflow as done, appends a final summary message,
    and persists findings to Mem0 semantic memory for future runs.
    """
    logger.info("workflow_complete", company_id=state["company_id"])

    # ── Mem0: persist findings for cross-session recall ────────────────────
    store_assessment_memory(state["company_id"], state)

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

    workflow.add_node("supervisor",     supervisor_node)
    workflow.add_node("sec_analyst",    sec_analyst_node)
    workflow.add_node("scorer",         scorer_node)
    workflow.add_node("evidence_agent", evidence_node)
    workflow.add_node("value_creator",  value_creator_node)
    workflow.add_node("hitl_approval",  hitl_approval_node)
    workflow.add_node("complete",       complete_node)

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

    for agent in ["sec_analyst", "scorer", "evidence_agent", "value_creator"]:
        workflow.add_edge(agent, "supervisor")

    workflow.add_edge("hitl_approval", "supervisor")
    workflow.add_edge("complete", END)
    workflow.set_entry_point("supervisor")

    return workflow.compile(checkpointer=MemorySaver())


# ── Module-level compiled graph ───────────────────────────────────────────────
dd_graph = create_due_diligence_graph()