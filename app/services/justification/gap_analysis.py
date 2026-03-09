"""
app/services/justification/gap_analysis.py
Member A — Gap Analysis

Two functions called by C's generate_justification():
    _identify_gaps()   → what's missing for the next scoring level
    _assess_strength() → how strong is the overall evidence
"""

from __future__ import annotations

from typing import List
import structlog

from app.models.enums import Dimension, ScoreLevel
from app.services.generation.generator import CitedEvidence
from app.services.retrieval.hybrid import RetrievedDocument
from app.services.integration.cs3_client import CS3Client

logger = structlog.get_logger()

cs3 = CS3Client()


async def _identify_gaps(
    company_id: str,
    dimension: str,
    current_level: int,
    evidence: List[RetrievedDocument],
) -> List[str]:
    """
    Find what criteria are missing for the next scoring level.

    Fetches the next level's rubric from CS3 (local constants, no HTTP)
    and checks which keywords are absent from the retrieved evidence text.
    Returns up to 5 gap strings for IC presentation.
    """
    if current_level >= 5:
        return []  # already at top level

    try:
        next_level = ScoreLevel(current_level + 1)
        next_rubrics = await cs3.get_rubric(Dimension(dimension), next_level)
    except Exception as e:
        logger.warning("gap_rubric_fetch_failed", dimension=dimension,
                       next_level=current_level + 1, error=str(e))
        return []

    if not next_rubrics:
        return []

    next_rubric = next_rubrics[0]
    evidence_text = " ".join(e.content.lower() for e in evidence)

    gaps = [
        f"No evidence of '{kw}' (Level {next_level.value} criterion)"
        for kw in next_rubric.keywords
        if kw.lower() not in evidence_text
    ]

    logger.info("gaps_identified", company_id=company_id,
                dimension=dimension, count=len(gaps[:5]))
    return gaps[:5]


def _assess_strength(cited: List[CitedEvidence]) -> str:
    """
    Assess overall evidence strength from cited evidence list.

    Uses:
        relevance_score  — RRF score from hybrid retrieval
        keywords_matched — how many rubric keywords each doc matched

    Returns "strong", "moderate", or "weak".
    """
    if not cited:
        return "weak"

    avg_score   = sum(e.relevance_score       for e in cited) / len(cited)
    avg_matches = sum(len(e.keywords_matched) for e in cited) / len(cited)

    if avg_score >= 0.8 and avg_matches >= 2:
        return "strong"
    elif avg_score >= 0.5 or avg_matches >= 1:
        return "moderate"
    return "weak"