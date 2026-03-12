"""
app/routers/justify.py
Member A — Justify API

POST /api/v1/justify
    Takes company_id + dimension, runs the full justification pipeline,
    returns a ScoreJustification with cited evidence, gaps, and IC summary.
"""

from __future__ import annotations

from typing import List, Optional, Union
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, field_validator
import structlog

from app.services.justification.generate_justification import generate_justification
from app.services.retrieval.hybrid import HybridRetriever, HyDERetriever
from app.services.llm.router import ModelRouter

logger = structlog.get_logger()

router = APIRouter(tags=["Justification"])


_hybrid_retriever = HybridRetriever()
_router           = ModelRouter()
_retriever        = HyDERetriever(base_retriever=_hybrid_retriever, router=_router)


# ── Request / Response models ─────────────────────────────────────────────────

class JustifyRequest(BaseModel):
    company_id: str           # e.g. "JPM" or UUID string
    dimension: str            # e.g. "ai_governance", "data_infrastructure"
    score: float              # numeric score 0-100 from CS3
    level: int                # score level 1-5
    level_name: str           # e.g. "Good"
    rubric_criteria: str      # rubric text for this level from CS3
    rubric_keywords: Union[List[str], str] # keywords from CS3 rubric
    top_k: int = 15           # how many evidence docs to retrieve

    @field_validator('rubric_keywords', mode='before')
    @classmethod
    def convert_keywords_to_list(cls, v):
        if isinstance(v, str):
            return [kw.strip() for kw in v.split(",")] if v else []
        return v if isinstance(v, list) else []


class CitedEvidenceResponse(BaseModel):
    doc_id: str
    content: str
    source: str
    keywords_matched: List[str]
    relevance_score: float


class JustifyResponse(BaseModel):
    company_id: str
    dimension: str
    score: float
    level: int
    level_name: str
    cited_evidence: List[CitedEvidenceResponse]
    gaps: List[str]
    evidence_strength: str
    summary: str


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post(
    "/justify",
    response_model=JustifyResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate score justification for a dimension",
    description=(
        "Runs the full justification pipeline: hybrid search → evidence matching "
        "→ gap analysis → LLM summary. Returns a cited IC-ready justification."
    ),
)
async def justify(payload: JustifyRequest) -> JustifyResponse:
    """
    Generate a score justification for a single dimension.

    Uses:
      - HybridRetriever (BM25 + dense + RRF) to find relevant evidence
      - _match_to_rubric() to cite matched evidence
      - _identify_gaps() to find missing Level N+1 criteria
      - _assess_strength() to judge evidence quality
      - LLM to write the IC memo summary
    """
    logger.info(
        "justify_request",
        company_id=payload.company_id,
        dimension=payload.dimension,
        score=payload.score,
    )

    try:
        result = await generate_justification(
            company_id=payload.company_id,
            dimension=payload.dimension,
            score=payload.score,
            level=payload.level,
            level_name=payload.level_name,
            rubric_criteria=payload.rubric_criteria,
            rubric_keywords=payload.rubric_keywords,
            retriever=_retriever,
            top_k=payload.top_k,
        )
    except Exception as e:
        logger.error("justify_failed", company_id=payload.company_id,
                     dimension=payload.dimension, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Justification failed: {str(e)}",
        )

    return JustifyResponse(
        company_id=result.company_id,
        dimension=result.dimension,
        score=result.score,
        level=result.level,
        level_name=result.level_name,
        cited_evidence=[
            CitedEvidenceResponse(
                doc_id=e.doc_id,
                content=e.content,
                source=e.source,
                keywords_matched=e.keywords_matched,
                relevance_score=e.relevance_score,
            )
            for e in result.cited_evidence
        ],
        gaps=result.gaps,
        evidence_strength=result.evidence_strength,
        summary=result.summary,
    )