"""
Task 10.4 — Agentic Due Diligence Workflow (10 pts)
File: exercises/agentic_due_diligence.py

Entry point for the complete multi-agent due diligence workflow.
Calls dd_graph.ainvoke() with a clean initial state and returns
the fully populated DueDiligenceState when the workflow completes.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
BEFORE RUNNING THIS FILE you need:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
1. Member A's agents/specialists.py — defines sec_agent, scoring_agent,
   evidence_agent, value_agent with .analyze()/.calculate()/.justify()/.plan()
2. Member A's mcp/server.py running on port 3000
   Start with: python mcp/server.py
3. FastAPI backend running on port 8000
   Start with: poetry run uvicorn app.main:app --reload

Run this file:
    poetry run python exercises/agentic_due_diligence.py

Or import run_due_diligence() in other scripts:
    from exercises.agentic_due_diligence import run_due_diligence
    result = await run_due_diligence("NVDA", "full")
"""

import asyncio
import uuid
import structlog

from agents.state import DueDiligenceState, build_initial_state
from agents.supervisor import dd_graph
from observability.metrics import (
    record_workflow_started,
    record_workflow_complete,
    record_workflow_failed,
)

logger = structlog.get_logger(__name__)

async def run_due_diligence(
    company_id: str,
    assessment_type: str = "full",
) -> DueDiligenceState:
    """
    Run the complete agentic due diligence workflow for a company.

    Builds a clean initial state, hands it to the LangGraph workflow,
    and returns the fully populated state when all agents have finished.

    The workflow runs these agents in order (supervised by supervisor_node):
        1. SECAnalysisAgent   → fills sec_analysis
        2. ScoringAgent       → fills scoring_result (may trigger HITL)
        3. EvidenceAgent      → fills evidence_justifications
        4. ValueCreationAgent → fills value_creation_plan (may trigger HITL)
                              → skipped for assessment_type="screening"

    If HITL triggers (score outside [40,85] or EBITDA > 5%):
        → hitl_approval_node fires, auto-approves, workflow continues.

    Args:
        company_id:      Ticker to assess. e.g. "NVDA", "JPM", "GS"
        assessment_type: "full" runs all agents.
                         "screening" skips Evidence + Value Creation.
                         "limited" runs SEC + Scoring + Evidence only.

    Returns:
        Completed DueDiligenceState with all output fields populated.
        Key fields to check in the result:
            result["scoring_result"]["org_air"]  — the Org-AI-R score
            result["requires_approval"]          — True if HITL fired
            result["approval_status"]            — "approved" / None
            result["completed_at"]               — timestamp when done
            result["messages"]                   — full audit trail
    """
    print(f"DEBUG: About to call record_workflow_started for {assessment_type}")
    logger.info(
        "workflow_starting",
        company_id=company_id,
        assessment_type=assessment_type,
        action="calling_record_workflow_started",
    )
    record_workflow_started(assessment_type)
    print(f"DEBUG: record_workflow_started completed for {assessment_type}")
    logger.info("workflow_metric_started_recorded", assessment_type=assessment_type)

    try:
        initial_state: DueDiligenceState = build_initial_state(
            company_id, assessment_type, "analyst"
        )

        # Each run gets a unique thread_id so LangGraph checkpoints it separately.
        # This is important for HITL — if the workflow pauses for human approval,
        # LangGraph uses this ID to resume the right job when approval comes in.
        config = {
            "configurable": {
                "thread_id": f"dd-{company_id}-{uuid.uuid4()}"
            }
        }

        result = await dd_graph.ainvoke(initial_state, config)

        logger.info(
            "workflow_completed",
            company_id=company_id,
            assessment_type=assessment_type,
            action="calling_record_workflow_complete",
        )
        record_workflow_complete(assessment_type)
        logger.info("workflow_metric_complete_recorded", assessment_type=assessment_type)

        return result

    except Exception as e:
        # Record failure metric before re-raising
        logger.error(
            "workflow_failed",
            company_id=company_id,
            assessment_type=assessment_type,
            error=str(e),
            action="calling_record_workflow_failed",
        )
        record_workflow_failed(assessment_type)
        logger.info("workflow_metric_failed_recorded", assessment_type=assessment_type)
        raise


async def main():
    print("=" * 60)
    print("PE Org-AI-R: Agentic Due Diligence")
    print("=" * 60)

    result = await run_due_diligence("NVDA", "full")

    # ── Results ───────────────────────────────────────────────────────────────
    scoring = result.get("scoring_result") or {}
    print(f"\nOrg-AI-R: {scoring.get('org_air', 'N/A'):.1f}")
    print(f"HITL Required: {result.get('requires_approval', False)}")
    print(f"Status: {result.get('approval_status', 'N/A')}")
    print(f"\nAll data came from CS1-CS4 via MCP tools.")


if __name__ == "__main__":
    asyncio.run(main())