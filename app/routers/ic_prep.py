from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from typing import List, Optional
import structlog

from app.services.workflows.ic_orchestrator import ICOrchestrator
from app.services.retrieval.hybrid import HybridRetriever
from app.models.enums import Dimension

logger = structlog.get_logger()
router = APIRouter(tags=["IC Prep"])

_retriever = HybridRetriever()
_orchestrator = ICOrchestrator(retriever=_retriever)

class ICPrepRequest(BaseModel):
    company_id: str
    focus_dimensions: Optional[List[str]] = None

@router.post("/rag/ic-prep", status_code=status.HTTP_200_OK)
async def ic_prep(payload: ICPrepRequest):
    try:
        dims = None
        if payload.focus_dimensions:
            dims = [Dimension(d) for d in payload.focus_dimensions]

        pkg = await _orchestrator.prepare_meeting(
            ticker=payload.company_id,
            focus_dimensions=dims,
        )
        return {
            "company_id": payload.company_id,
            "overall_score": pkg.assessment.org_air_score,
            "recommendation": pkg.recommendation,
            "executive_summary": pkg.executive_summary,
            "strengths": pkg.key_strengths,
            "risks": pkg.key_risks,
            "dimensions": [
                {
                    "key": dim,
                    "label": dim.replace("_", " ").title(),
                    "score": j.score,
                    "level": j.level,
                    "level_name": j.level_name,
                    "summary": j.summary,
                    "gap": j.gaps[0] if j.gaps else None,
                }
                for dim, j in pkg.dimension_justifications.items()
            ],
        }
    except Exception as e:
        logger.error("ic_prep_failed", company_id=payload.company_id, error=str(e))
        raise HTTPException(status_code=500, detail=f"IC prep failed: {str(e)}")