"""
Task 10.1 — LangGraph State Definitions  (Member C)
File: agents/state.py

This file defines the SHARED MEMORY that every agent reads and writes.
Think of it as a baton in a relay race — it starts empty, gets filled
as each agent completes its work, and ends fully populated.

No imports from app/ are needed here.
This file has ZERO dependencies on CS1, CS2, CS3, or CS4.

Exports:
    AgentMessage        — one message in the conversation log
    DueDiligenceState   — the shared state dict passed between all nodes
    build_initial_state — helper to create a clean starting state

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FOR MEMBER A (agents/specialists.py + agents/supervisor.py)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Import:
    from agents.state import DueDiligenceState, AgentMessage

Each specialist node receives state: DueDiligenceState and returns a dict
of ONLY the fields it wants to update. Example:

    async def sec_analyst_node(state: DueDiligenceState) -> dict:
        company_id = state["company_id"]
        # ... do work ...
        return {
            "sec_analysis": {"company_id": company_id, "findings": [...]},
            "messages": [{
                "role": "assistant",
                "content": f"SEC analysis complete for {company_id}",
                "agent_name": "sec_analyst",
                "timestamp": datetime.now(timezone.utc),
            }]
        }

supervisor_node reads state and returns {"next_agent": "<node_name>"}.
Possible next_agent values:
    "sec_analyst", "scorer", "evidence_agent", "value_creator",
    "hitl_approval", "complete"

Wire the graph in agents/supervisor.py:
    from agents.state import DueDiligenceState
    from langgraph.graph import StateGraph, END
    from langgraph.checkpoint.memory import MemorySaver

    workflow = StateGraph(DueDiligenceState)
    # add_node / add_edge / add_conditional_edges / set_entry_point ...
    dd_graph = workflow.compile(checkpointer=MemorySaver())

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
FOR MEMBER B (services/integration/portfolio_data_service.py)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
No import needed. PortfolioDataService is called by the MCP tools,
not by agents. B's files are fully independent of agents/state.py.
"""

import operator
from datetime import datetime, timezone
from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict


# ─────────────────────────────────────────────────────────────────────────────
# AgentMessage
#
# Every time an agent finishes its work, it appends one of these to the
# 'messages' list in the state. This builds a readable conversation log
# of everything that happened during the workflow.
#
# Example:
#   {
#       "role": "assistant",
#       "content": "SEC analysis complete for NVDA",
#       "agent_name": "sec_analyst",
#       "timestamp": datetime.now(timezone.utc),
#   }
# ─────────────────────────────────────────────────────────────────────────────

class AgentMessage(TypedDict):
    """One message appended to the conversation log by any agent."""

    role: Literal["user", "assistant", "system", "tool"]
    # Who produced this message:
    #   "user"      → the human analyst who triggered the workflow
    #   "assistant" → a specialist agent (SEC, Scoring, Evidence, Value)
    #   "system"    → the HITL gate or supervisor
    #   "tool"      → raw output from an MCP tool call

    content: str
    # What the agent said / what happened
    # e.g. "Org-AI-R = 92.1 [REQUIRES APPROVAL]"

    agent_name: Optional[str]
    # Which agent wrote this message
    # e.g. "sec_analyst", "scorer", "evidence_agent", "value_creator", "hitl"

    timestamp: datetime
    # When the message was created — always use datetime.now(timezone.utc)


# ─────────────────────────────────────────────────────────────────────────────
# DueDiligenceState
#
# This is THE state object. It is a TypedDict — basically a plain Python
# dictionary with declared key names and types. LangGraph passes this dict
# from node to node. Each node receives it, does its work, and returns a
# dict of ONLY the fields it wants to update.
#
# LangGraph merges those updates back into the state automatically.
# The one special case is 'messages' — it uses operator.add as a reducer,
# which means new messages are APPENDED (not replaced).
#
# Field groups:
#   1. Input fields       — set at the start, never changed
#   2. Message bus        — append-only log of all agent activity
#   3. Agent outputs      — each agent fills in its own field
#   4. Workflow control   — supervisor reads these to decide routing
#   5. Metadata           — timestamps, token count, error tracking
# ─────────────────────────────────────────────────────────────────────────────

class DueDiligenceState(TypedDict):
    """
    Shared state passed between every node in the LangGraph workflow.

    Rules:
    - Each node returns a dict of ONLY the fields it changes.
    - LangGraph merges that dict back into the state automatically.
    - 'messages' is the exception: it APPENDS (via operator.add reducer),
      all other fields REPLACE.
    - The supervisor checks which output fields are None to decide routing.
    - requires_approval + approval_status together form the HITL gate.

    Lifecycle of a typical output field:
        START   → None   (not yet computed)
        RUNNING → {...}  (agent has written its result)
        END     → {...}  (supervisor saw it, moved on)
    """

    # ── 1. Input fields (set once at launch, never changed) ──────────────────

    company_id: str
    # The ticker being assessed. e.g. "NVDA", "JPM", "GS"

    assessment_type: Literal["screening", "limited", "full"]
    # Controls how much work agents do:
    #   "screening" → SEC + Scoring only, skips Evidence + Value Creation
    #   "limited"   → SEC + Scoring + Evidence, skips Value Creation
    #   "full"      → all four specialist agents run

    requested_by: str
    # Who launched this workflow. e.g. "analyst", "portfolio_manager"

    # ── 2. Message bus (append-only — operator.add reducer) ──────────────────
    # Annotated[List[...], operator.add] tells LangGraph:
    # "When a node returns messages=[X], APPEND X to the existing list."
    # Without this, LangGraph would REPLACE the list, losing earlier messages.
    # Never return messages=[] to clear it — that would wipe the audit trail.

    messages: Annotated[List[AgentMessage], operator.add]
    # Append-only conversation log. Every agent adds its own entry.
    # At workflow end this contains the full audit trail of what happened.

    # ── 3. Agent outputs (start as None, each agent fills its own field) ─────
    # The supervisor checks these every pass to decide what runs next.
    # An agent should ONLY return its own field — never touch another's.

    sec_analysis: Optional[Dict[str, Any]]
    # Written by: SECAnalysisAgent
    # Contains: company_id, findings (list from CS2), dimensions_covered
    # Example: {"company_id": "NVDA", "findings": [...], "dimensions_covered": [...]}

    talent_analysis: Optional[Dict[str, Any]]
    # Not used in base CS5 — kept for extensibility. Stays None.

    scoring_result: Optional[Dict[str, Any]]
    # Written by: ScoringAgent
    # Contains: org_air, vr_score, hr_score, synergy_score, dimension_scores
    # Example: {"org_air": 92.1, "vr_score": 88.4, "hr_score": 91.2, ...}

    evidence_justifications: Optional[Dict[str, Any]]
    # Written by: EvidenceAgent
    # Contains: company_id + justifications dict (dimension → ScoreJustification)
    # Example: {"company_id": "NVDA", "justifications": {"data_infrastructure": {...}}}

    value_creation_plan: Optional[Dict[str, Any]]
    # Written by: ValueCreationAgent
    # Contains: company_id + gap_analysis (initiatives, investment estimate)
    # Example: {"company_id": "NVDA", "gap_analysis": {"initiatives": [...], ...}}

    # ── 4. Workflow control (supervisor reads + writes these every pass) ──────

    next_agent: Optional[str]
    # Supervisor sets this every pass. LangGraph's conditional edge reads it.
    # Values: "sec_analyst", "scorer", "evidence_agent",
    #         "value_creator", "hitl_approval", "complete"

    requires_approval: bool
    # Set to True by ScoringAgent when: org_air > 85 OR org_air < 40
    # Set to True by ValueCreationAgent when: projected_ebitda_pct > 5.0
    # Once True, stays True forever — it is a permanent audit record.
    # Starts as False.

    approval_reason: Optional[str]
    # Human-readable explanation of why approval was needed.
    # e.g. "Score 92.1 outside normal range [40, 85]"
    # e.g. "EBITDA 8.2% > 5%"

    approval_status: Optional[Literal["pending", "approved", "rejected"]]
    # The HITL gate mechanism:
    #   None       → HITL not triggered yet
    #   "pending"  → gate is LOCKED — supervisor routes to hitl_approval
    #   "approved" → gate is OPEN   — supervisor continues normally
    #   "rejected" → workflow should stop
    # Supervisor check: requires_approval=True AND approval_status="pending"
    # Once status becomes "approved", that check is False → normal flow resumes.

    approved_by: Optional[str]
    # Who approved. "exercise_auto_approve" in the exercise.
    # In production: Slack username or email of the approving partner.

    # ── 5. Metadata ───────────────────────────────────────────────────────────

    started_at: datetime
    # Set when the workflow is first created. Never changed.
    # Always use datetime.now(timezone.utc)

    completed_at: Optional[datetime]
    # Set by complete_node when the graph terminates successfully.
    # None while the workflow is still running.

    total_tokens: int
    # Running count of LLM tokens used across all agents. Starts at 0.

    error: Optional[str]
    # If any agent crashes, the error message goes here. None = no error.


# ─────────────────────────────────────────────────────────────────────────────
# build_initial_state()
#
# Creates a clean starting state before the workflow begins.
# All agent output fields are None, messages is empty, approval fields are
# unset. Call this in exercises/agentic_due_diligence.py.
# ─────────────────────────────────────────────────────────────────────────────

def build_initial_state(
    company_id: str,
    assessment_type: Literal["screening", "limited", "full"] = "full",
    requested_by: str = "analyst",
) -> DueDiligenceState:
    """
    Create a clean starting state for a new workflow run.

    Usage (Member C — exercises/agentic_due_diligence.py):
        from agents.state import build_initial_state
        initial_state = build_initial_state("NVDA", "full", "analyst")
        config = {"configurable": {"thread_id": f"dd-NVDA-{datetime.now().isoformat()}"}}
        result = await dd_graph.ainvoke(initial_state, config)

    Args:
        company_id:      Ticker to assess. e.g. "NVDA"
        assessment_type: How deep to go. Default "full" runs all agents.
        requested_by:    Who is requesting this. Default "analyst".

    Returns:
        DueDiligenceState with all fields at their correct starting values.
    """
    return DueDiligenceState(
        # Inputs
        company_id=company_id,
        assessment_type=assessment_type,
        requested_by=requested_by,
        # Message bus — starts empty, agents append to it
        messages=[],
        # Agent outputs — all None until each agent runs
        sec_analysis=None,
        talent_analysis=None,
        scoring_result=None,
        evidence_justifications=None,
        value_creation_plan=None,
        # Workflow control — starts with no routing decision and no HITL flag
        next_agent=None,
        requires_approval=False,
        approval_reason=None,
        approval_status=None,
        approved_by=None,
        # Metadata
        started_at=datetime.now(timezone.utc),
        completed_at=None,
        total_tokens=0,
        error=None,
    )