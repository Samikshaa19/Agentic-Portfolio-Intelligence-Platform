"""
app/routers/due_diligence.py

Task 2 — POST /api/v1/due-diligence endpoint

Wraps the LangGraph agentic workflow (exercises/agentic_due_diligence.py)
as a FastAPI endpoint so the Portfolio Dashboard can trigger it via HTTP
instead of requiring a terminal session.

Endpoint:
    POST /api/v1/due-diligence
    Body:  { "company_id": "NVDA", "assessment_type": "full" }
    Returns: serialised DueDiligenceState with all agent outputs

Assessment types:
    "full"       → SEC + Scoring + Evidence + Value Creation (all 4 agents)
    "screening"  → SEC + Scoring only (fast path)
    "limited"    → SEC + Scoring + Evidence (no value creation plan)

The endpoint is async — it awaits the full LangGraph run before returning.
Typical runtime: 30–90 seconds depending on assessment_type and LLM latency.
"""

import asyncio
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

import structlog
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["Agentic Due Diligence"])


# ── Request / Response models ─────────────────────────────────────────────────

class DueDiligenceRequest(BaseModel):
    """Request body for POST /api/v1/due-diligence."""

    company_id: str = Field(
        ...,
        description="Company ticker, e.g. 'NVDA', 'JPM', 'GS'",
        min_length=1,
        max_length=10,
    )
    assessment_type: Literal["full", "screening", "limited"] = Field(
        default="full",
        description=(
            "full       → all 4 agents (SEC, Scoring, Evidence, Value Creation)\n"
            "screening  → SEC + Scoring only\n"
            "limited    → SEC + Scoring + Evidence (no value creation plan)"
        ),
    )


class DueDiligenceResponse(BaseModel):
    """
    Serialised output of a completed DueDiligenceState.

    All optional fields mirror the nullable agent outputs in DueDiligenceState —
    they are None when the assessment_type skips the corresponding agent.
    """

    # ── Inputs echoed back ────────────────────────────────────────────────────
    company_id: str
    assessment_type: str

    # ── Agent outputs ─────────────────────────────────────────────────────────
    sec_analysis: Optional[Dict[str, Any]] = None
    scoring_result: Optional[Dict[str, Any]] = None
    evidence_justifications: Optional[Dict[str, Any]] = None
    value_creation_plan: Optional[Dict[str, Any]] = None

    # ── HITL fields ───────────────────────────────────────────────────────────
    requires_approval: bool = False
    approval_reason: Optional[str] = None
    approval_status: Optional[str] = None
    approved_by: Optional[str] = None

    # ── Metadata ──────────────────────────────────────────────────────────────
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    total_tokens: int = 0
    error: Optional[str] = None

    # ── Message audit trail ───────────────────────────────────────────────────
    messages: List[Dict[str, Any]] = Field(default_factory=list)

    class Config:
        # Allow datetime objects from the state dict to serialise correctly
        json_encoders = {datetime: lambda v: v.isoformat() if v else None}


# ── Helper: serialise a raw state dict into the response model ────────────────

def _serialise_state(state: Dict[str, Any]) -> DueDiligenceResponse:
    """
    Convert the raw DueDiligenceState TypedDict returned by dd_graph.ainvoke()
    into a clean Pydantic response object.

    Handles:
    - datetime objects (started_at, completed_at, message timestamps)
    - None fields from skipped agents
    - Message list where each item may contain a datetime 'timestamp'
    """

    def _clean_message(msg: Dict[str, Any]) -> Dict[str, Any]:
        """Normalise a single message dict — convert datetime to ISO string."""
        out = dict(msg)
        if isinstance(out.get("timestamp"), datetime):
            out["timestamp"] = out["timestamp"].isoformat()
        return out

    messages = [
        _clean_message(m) for m in (state.get("messages") or [])
    ]

    return DueDiligenceResponse(
        company_id=state.get("company_id", ""),
        assessment_type=state.get("assessment_type", "full"),
        sec_analysis=state.get("sec_analysis"),
        scoring_result=state.get("scoring_result"),
        evidence_justifications=state.get("evidence_justifications"),
        value_creation_plan=state.get("value_creation_plan"),
        requires_approval=state.get("requires_approval", False),
        approval_reason=state.get("approval_reason"),
        approval_status=state.get("approval_status"),
        approved_by=state.get("approved_by"),
        started_at=state.get("started_at"),
        completed_at=state.get("completed_at"),
        total_tokens=state.get("total_tokens", 0),
        error=state.get("error"),
        messages=messages,
    )


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post(
    "/due-diligence",
    response_model=DueDiligenceResponse,
    status_code=status.HTTP_200_OK,
    summary="Run agentic due diligence workflow",
    description=(
        "Triggers the full LangGraph multi-agent due diligence workflow for a "
        "given company. Returns the completed state including Org-AI-R score, "
        "HITL status, evidence justifications, value creation plan, and the "
        "full message audit trail. "
        "Typical runtime: 30–90 seconds."
    ),
)
async def run_due_diligence_endpoint(
    payload: DueDiligenceRequest,
) -> DueDiligenceResponse:
    """
    POST /api/v1/due-diligence

    Accepts a company_id (ticker) and assessment_type, runs the LangGraph
    workflow, and returns the full completed state.

    The workflow is intentionally synchronous from the caller's perspective —
    we await the full run before returning. The dashboard shows a spinner
    while this request is in flight.

    Raises:
        422 — if company_id or assessment_type is invalid (Pydantic)
        500 — if the LangGraph workflow raises an unhandled exception
    """
    company_id = payload.company_id.upper().strip()
    assessment_type = payload.assessment_type

    logger.info(
        "due_diligence_request_received",
        company_id=company_id,
        assessment_type=assessment_type,
    )

    try:
        # Late import — avoids loading LangGraph + agents at server startup
        # which would significantly slow cold-start time.
        from exercises.agentic_due_diligence import run_due_diligence

        logger.info(
            "due_diligence_workflow_starting",
            company_id=company_id,
            assessment_type=assessment_type,
        )

        # Metrics are recorded inside run_due_diligence() to avoid duplication
        state = await run_due_diligence(
            company_id=company_id,
            assessment_type=assessment_type,
        )
        # Extract Org-AI-R for logging (may be None if scoring agent failed)
        scoring = state.get("scoring_result") or {}
        org_air = scoring.get("org_air")

        logger.info(
            "due_diligence_workflow_complete",
            company_id=company_id,
            assessment_type=assessment_type,
            org_air=org_air,
            requires_approval=state.get("requires_approval", False),
            approval_status=state.get("approval_status"),
            message_count=len(state.get("messages") or []),
        )

        return _serialise_state(state)

    except ImportError as exc:
        # agents/specialists.py or dd_graph not available
        logger.error(
            "due_diligence_import_error",
            company_id=company_id,
            error=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"Agentic workflow unavailable: {str(exc)}. "
                "Ensure agents/specialists.py and mcp/server.py are present."
            ),
        )

    except Exception as exc:
        logger.error(
            "due_diligence_workflow_failed",
            company_id=company_id,
            assessment_type=assessment_type,
            error=str(exc),
            error_type=type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Due diligence workflow failed for {company_id}: {str(exc)}",
        )