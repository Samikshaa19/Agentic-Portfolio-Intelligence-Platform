"""


Exposes ChromaDB hybrid search via FastAPI.
Used by IC Orchestrator and Streamlit UI to retrieve
evidence chunks for a given company + query + dimension.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
import structlog
from fastapi import APIRouter, HTTPException, Query, status

from app.services.retrieval.hybrid import HybridRetriever

logger = structlog.get_logger()
from app.services.justification.llm_orchestration import sanitize_input

router = APIRouter(prefix="/search", tags=["Search"])

_retriever = HybridRetriever(persist_dir="./chroma_data")


# ---------------------------------------------------------------------------
# Response schema (plain dict — no Pydantic needed for this)
# ---------------------------------------------------------------------------

def _format_result(doc) -> Dict[str, Any]:
    return {
        "doc_id":      doc.doc_id,
        "content":     doc.content,
        "score":       round(doc.score, 4),
        "method":      doc.retrieval_method,
        "source_type": doc.metadata.get("source_type", ""),
        "dimension":   doc.metadata.get("dimension", ""),
        "company_id":  doc.metadata.get("company_id", ""),
        "confidence":  doc.metadata.get("confidence", ""),
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@router.get(
    "",
    summary="Search evidence chunks in ChromaDB",
    response_model=List[Dict[str, Any]],
)
def search_evidence(
    query:      str           = Query(..., description="Natural language search query"),
    company_id: str           = Query("", description="Company UUID or ticker to filter results"),
    dimension:  Optional[str] = Query(None, description="Dimension to filter e.g. ai_governance"),
    top_k:      int           = Query(10, ge=1, le=50, description="Number of results to return"),
):
    """
    Search ChromaDB for evidence chunks relevant to a query.

    Filters by company_id always.
    Optionally filters by dimension.

    Example:
        GET /api/v1/search?query=AI+governance+policy&company_id=0c5c7684-...&dimension=ai_governance
    """
    try:
        # Build filter - use company_id field for filtering
        if company_id and dimension:
            filter_metadata: Dict = {
                "$and": [
                    {"company_id": {"$eq": company_id}},
                    {"dimension":  {"$eq": dimension}},
                ]
            }
        elif company_id:
            filter_metadata: Dict = {"company_id": {"$eq": company_id}}
        elif dimension:
            filter_metadata: Dict = {"dimension": {"$eq": dimension}}
        else:
            filter_metadata: Dict = {}

        results = _retriever.retrieve(
            query=query,
            k=top_k,
            filter_metadata=filter_metadata,
        )

        logger.info(
            "search_executed",
            query=query,
            company_id=company_id,
            dimension=dimension,
            top_k=top_k,
            results_found=len(results),
        )

        return [_format_result(r) for r in results]

    except Exception as e:
        logger.error("search_failed", query=query, company_id=company_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Search failed: {str(e)}",
        )


@router.get(
    "/dimensions",
    summary="Search evidence for all 7 dimensions at once",
    response_model=Dict[str, List[Dict[str, Any]]],
)
def search_all_dimensions(
    query:      str = Query(..., description="Natural language search query"),
    company_id: str = Query(..., description="Company UUID"),
    top_k:      int = Query(5, ge=1, le=20, description="Results per dimension"),
):
    """
    Run search across all 7 dimensions and return top-k per dimension.

    Useful for IC prep — one call returns evidence for every dimension.

    Example:
        GET /api/v1/search/dimensions?query=AI+strategy&company_id=0c5c7684-...
    """
    dimensions = [
        "data_infrastructure",
        "ai_governance",
        "technology_stack",
        "talent",
        "leadership",
        "use_case_portfolio",
        "culture",
    ]

    results_by_dimension: Dict[str, List[Dict[str, Any]]] = {}

    for dim in dimensions:
        try:
            results = _retriever.retrieve(
                query=query,
                k=top_k,
                filter_metadata={
                    "$and": [
                        {"company_id": {"$eq": company_id}},
                        {"dimension":  {"$eq": dim}},
                    ]
                },
            )
            results_by_dimension[dim] = [_format_result(r) for r in results]
        except Exception as e:
            logger.warning("dimension_search_failed", dimension=dim, error=str(e))
            results_by_dimension[dim] = []

    logger.info(
        "all_dimensions_searched",
        query=query,
        company_id=company_id,
        dimensions_with_results=sum(1 for v in results_by_dimension.values() if v),
    )

    return results_by_dimension