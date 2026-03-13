"""
CS4 Task 8.0b: Justification Coordinator (Member C)
File: app/services/justification/generate_justification.py

Wires all three members' justification parts together:
    Member B — _match_to_rubric()         fills cited_evidence
    Member A — gaps + evidence_strength   passed in as arguments
    Member C — orchestrate_justification() fills summary, score, level, level_name

HyDE wiring (Member B):
    retriever is now Union[HybridRetriever, HyDERetriever].
    HyDERetriever.retrieve() accepts the same signature as HybridRetriever.retrieve()
    but enriches the query with a hypothetical document before searching.
    No other changes needed in this file.
"""

from __future__ import annotations

import re
from typing import List, Optional, Union
import structlog

from app.services.generation.generator import (
    ScoreJustification,
    _match_to_rubric,
)
from app.services.justification.llm_orchestration import orchestrate_justification
from app.services.justification.gap_analysis import _identify_gaps, _assess_strength
from app.services.retrieval.hybrid import HybridRetriever, HyDERetriever  # ← added HyDERetriever

logger = structlog.get_logger()


async def generate_justification(
    company_id: str,
    dimension: str,
    score: float,
    level: int,
    level_name: str,
    rubric_criteria: str,
    rubric_keywords: List[str],
    retriever: Union[HybridRetriever, HyDERetriever],  # ← accepts both
    gaps: Optional[List[str]] = None,
    evidence_strength: str = "moderate",
    top_k: int = 15,
) -> ScoreJustification:
    """
    Full justification pipeline for one dimension score.

    Member C coordinates:
        1. Hybrid retrieval of relevant evidence chunks
           (HyDERetriever generates a hypothesis first if passed in)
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
        retriever:         HybridRetriever or HyDERetriever (shared across calls)
        gaps:              Gap strings from Member A (optional — defaults to [])
        evidence_strength: "strong" | "moderate" | "weak" from Member A
        top_k:             How many docs to retrieve before matching

    Returns:
        Fully populated ScoreJustification object
    """
    if isinstance(rubric_keywords, str):
        if rubric_keywords:
            rubric_keywords = [kw.strip() for kw in rubric_keywords.split(",")]
        else:
            rubric_keywords = []
    
    # Ensure it's a list
    if not isinstance(rubric_keywords, list):
        rubric_keywords = []
    
    # Handle gaps if passed as string  
    if gaps is not None and isinstance(gaps, str):
        if gaps:
            gaps = [gap.strip() for gap in gaps.split(",")]
        else:
            gaps = []
    if gaps is None:
        gaps = []
    

    # Step 1 — Build search query from rubric keywords
    query = " ".join(rubric_keywords[:5]) if rubric_keywords else dimension.replace("_", " ")

    # Step 2 — Retrieve relevant evidence using hybrid search
    # Uses both dense (ChromaDB) + sparse (BM25) + RRF fusion
    # Documents are indexed with company_id=UUID and ticker=TICKER.
    # Detect which format the caller passed so the filter hits the right field.
    _UUID_RE = re.compile(
        r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
        re.IGNORECASE,
    )
    company_field = "company_id" if _UUID_RE.match(company_id) else "ticker"
    filter_metadata = {
        "$and": [
            {company_field: {"$eq": company_id}},
            {"dimension":   {"$eq": dimension}},
        ]
    }

    # Check if retriever is HyDERetriever and call with appropriate params
    if isinstance(retriever, HyDERetriever):
        retrieved_docs = await retriever.retrieve(
            query=query,
            dimension=dimension,
            score=score,
            level_name=level_name,
            keywords=rubric_keywords,
            k=top_k,
            filter_metadata=filter_metadata,
        )
    else:
        # HybridRetriever - no async needed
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