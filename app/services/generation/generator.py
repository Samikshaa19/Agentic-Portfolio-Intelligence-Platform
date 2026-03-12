"""
services/generation/generator.py
Member B — Evidence Matcher

Adds:
  - CitedEvidence     : dataclass holding one matched evidence item
  - ScoreJustification: dataclass holding the full justification result
  - _match_to_rubric(): matches retrieved docs to rubric keywords
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional
#from services.retrieval.hybrid import RetrievedDocument
from app.services.retrieval.hybrid import RetrievedDocument


# ─────────────────────────────────────────────
# DATA STRUCTURES
# ─────────────────────────────────────────────

@dataclass
class CitedEvidence:
    """
    One piece of evidence that supports a rubric criterion.

    Fields:
        doc_id          : unique ID of the source document
        content         : the actual text of the evidence chunk
        source          : where it came from e.g. "sec_10k", "job_posting"
        keywords_matched: which rubric keywords this doc satisfied
        relevance_score : RRF score from hybrid retrieval (higher = more relevant)
    """
    doc_id: str
    content: str
    source: str
    keywords_matched: List[str]
    relevance_score: float


@dataclass
class ScoreJustification:
    """
    Full justification result for one dimension score.
    Populated progressively by Members A, B, and C.

    Member B fills : cited_evidence
    Member A fills : gaps, evidence_strength
    Member C fills : summary, score, level, level_name
    """
    company_id: str
    dimension: str
    score: float                        = 0.0
    level: int                          = 0
    level_name: str                     = ""
    cited_evidence: List[CitedEvidence] = field(default_factory=list)
    gaps: List[str]                     = field(default_factory=list)
    evidence_strength: str              = ""   # "strong" | "moderate" | "weak"
    summary: str                        = ""


# ─────────────────────────────────────────────
# MEMBER B — Evidence Matcher
# ─────────────────────────────────────────────

def _match_to_rubric(
    retrieved_docs: List[RetrievedDocument],
    rubric_keywords: List[str],
    max_cited: int = 5,
) -> List[CitedEvidence]:
    """
    Match retrieved evidence chunks against rubric keywords.

    For each retrieved doc, checks which rubric keywords appear in its text.
    Only keeps docs that match at least one keyword.
    Returns up to max_cited results, ranked by number of keyword matches
    first, then by relevance score as a tiebreaker.

    Args:
        retrieved_docs  : output from HybridRetriever.retrieve()
        rubric_keywords : keyword list from CS3 rubric for the current level
                          e.g. ["data lake", "data quality", "ml pipeline"]
        max_cited       : cap on how many CitedEvidence items to return (default 5)

    Returns:
        List of CitedEvidence, sorted best-match first, capped at max_cited.

    Example:
        retrieved_docs = [
            RetrievedDocument(doc_id="nvda_001",
                              content="NVDA maintains AWS data lakes with 99% quality scores",
                              metadata={"source": "sec_10k"},
                              score=0.91,
                              retrieval_method="hybrid"),
        ]
        rubric_keywords = ["data lake", "data quality", "ml pipeline"]

        → CitedEvidence(
            doc_id="nvda_001",
            content="NVDA maintains AWS data lakes with 99% quality scores",
            source="sec_10k",
            keywords_matched=["data lake", "data quality"],  # 2 of 3 matched
            relevance_score=0.91,
          )
    """
    # Convert to list if string
    if isinstance(rubric_keywords, str):
        rubric_keywords = [kw.strip() for kw in rubric_keywords.split(",")] if rubric_keywords else []
    elif not isinstance(rubric_keywords, list):
        rubric_keywords = []

    # Lowercase keywords once — avoids repeated .lower() calls in the inner loop
    lower_keywords = [kw.lower() for kw in rubric_keywords]

    matched: List[CitedEvidence] = []

    for doc in retrieved_docs:
        doc_text_lower = doc.content.lower()

        # Find which rubric keywords appear in this document's text
        matched_kws = [
            rubric_keywords[i]              # keep original casing for readability
            for i, lkw in enumerate(lower_keywords)
            if lkw in doc_text_lower
        ]

        # Only include docs that matched at least one keyword
        if not matched_kws:
            continue

        source = doc.metadata.get("source_type", doc.metadata.get("source", doc.metadata.get("signal_type", "unknown")))

        matched.append(CitedEvidence(
            doc_id=doc.doc_id,
            content=doc.content,
            source=source,
            keywords_matched=matched_kws,
            relevance_score=doc.score,
        ))

    # Sort: most keywords matched first, relevance score as tiebreaker
    matched.sort(key=lambda e: (len(e.keywords_matched), e.relevance_score), reverse=True)

    return matched[:max_cited]