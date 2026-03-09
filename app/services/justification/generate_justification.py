"""
CS4 Task 8.0b: Justification Coordinator (Member C)
File: app/services/justification/generate_justification.py

Wires all three members' justification parts together:
    Member B — _match_to_rubric()         fills cited_evidence
    Member A — gaps + evidence_strength   passed in as arguments
    Member C — orchestrate_justification() fills summary, score, level, level_name

Import paths match your actual codebase:
    generator.py  → app/services/generation/generator.py
    hybrid.py     → app/services/retrieval/hybrid.py
"""

from __future__ import annotations

from typing import List, Optional
import structlog

from app.services.generation.generator import (
    ScoreJustification,
    _match_to_rubric,
)
from app.services.justification.llm_orchestration import orchestrate_justification
from app.services.justification.gap_analysis import _identify_gaps, _assess_strength
from app.services.retrieval.hybrid import HybridRetriever

logger = structlog.get_logger()


async def generate_justification(
    company_id: str,
    dimension: str,
    score: float,
    level: int,
    level_name: str,
    rubric_criteria: str,
    rubric_keywords: List[str],
    retriever: HybridRetriever,
    gaps: Optional[List[str]] = None,
    evidence_strength: str = "moderate",
    top_k: int = 15,
) -> ScoreJustification:
    """
    Full justification pipeline for one dimension score.

    Member C coordinates:
        1. Hybrid retrieval of relevant evidence chunks
        2. Member B's evidence matching (_match_to_rubric)
        3. Member A's gaps and evidence_strength (passed in)
        4. Member C's LLM orchestration (orchestrate_justification)

    Args:
        company_id:        Company ticker e.g. "JPM"
        dimension:         Dimension name e.g. "ai_governance"
        score:             Numeric score 0-100
        level:             Score level 1-5
        level_name:        Level label e.g. "Good"
        rubric_criteria:   Text description of what this level means
        rubric_keywords:   Keywords from CS3 rubric for this level
        retriever:         HybridRetriever instance (shared across calls)
        gaps:              Gap strings from Member A (optional — defaults to [])
        evidence_strength: "strong" | "moderate" | "weak" from Member A
        top_k:             How many docs to retrieve before matching

    Returns:
        Fully populated ScoreJustification object
    """
    if gaps is None:
        gaps = []

    # Step 1 — Build search query from rubric keywords
    query = " ".join(rubric_keywords[:5]) if rubric_keywords else dimension.replace("_", " ")

    # Step 2 — Retrieve relevant evidence using hybrid search
    # Uses both dense (ChromaDB) + sparse (BM25) + RRF fusion
    filter_metadata = {
        "$and": [
            {"company_id": {"$eq": company_id}},
            {"dimension":  {"$eq": dimension}},
        ]
    }

    retrieved_docs = retriever.retrieve(
        query=query,
        k=top_k,
        filter_metadata=filter_metadata,
    )

    logger.info(
        "justification_evidence_retrieved",
        company_id=company_id,
        dimension=dimension,
        docs_retrieved=len(retrieved_docs),
    )

    # Step 3 — Member B: match retrieved docs to rubric keywords
    cited_evidence = _match_to_rubric(
        retrieved_docs=retrieved_docs,
        rubric_keywords=rubric_keywords,
    )

    # Step 3b — Member A: compute gaps and evidence strength from retrieved data
    if not gaps:
        gaps = await _identify_gaps(company_id, dimension, level, retrieved_docs)
    evidence_strength = _assess_strength(cited_evidence)

    # Step 4 — Build ScoreJustification and populate Member A + B fields
    justification = ScoreJustification(
        company_id=company_id,
        dimension=dimension,
    )
    justification.cited_evidence    = cited_evidence
    justification.gaps              = gaps
    justification.evidence_strength = evidence_strength

    # Step 5 — Member C: call LLM to generate summary and fill remaining fields
    justification = await orchestrate_justification(
        justification=justification,
        score=score,
        level=level,
        level_name=level_name,
        rubric_criteria=rubric_criteria,
    )

    logger.info(
        "justification_complete",
        company_id=company_id,
        dimension=dimension,
        score=score,
        evidence_count=len(cited_evidence),
        gaps_count=len(gaps),
        summary_length=len(justification.summary),
    )

    return justification