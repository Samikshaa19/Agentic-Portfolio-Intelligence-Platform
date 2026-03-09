"""

Fetches CS2 evidence for target companies from the CS3 API
and indexes it into ChromaDB for use by the IC Orchestrator.


"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.integration.cs2_client import CS2Client
from app.services.retrieval.hybrid import HybridRetriever
from app.services.retrieval.dimension_mapper import get_category_for_source

import structlog

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Target companies — extend as needed
# ---------------------------------------------------------------------------

TARGET_COMPANIES = {
    "JPM": "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0",
    "CAT": "c1a3b2f4-1111-4a8c-9c01-000000000001",
}

CHROMA_PERSIST_DIR = "./chroma_data"
CS3_BASE_URL       = "http://localhost:8000"


# ---------------------------------------------------------------------------
# Main indexing function
# ---------------------------------------------------------------------------

async def index_company(
    ticker:     str,
    company_id: str,
    client:     CS2Client,
    retriever:  HybridRetriever,
) -> int:
    """Fetch evidence for one company and index into ChromaDB."""

    logger.info("fetching_evidence", ticker=ticker, company_id=company_id)

    evidence_list = await client.get_evidence(company_id)

    if not evidence_list:
        logger.warning("no_evidence_found", ticker=ticker)
        return 0

    logger.info("evidence_fetched", ticker=ticker, count=len(evidence_list))

    docs = []
    for ev in evidence_list:
        # Map source_type → signal_category → primary dimension
        try:
            primary_dim = get_category_for_source(ev.source_type).value
        except Exception:
            primary_dim = "data_infrastructure"

        docs.append({
            "doc_id":   ev.evidence_id,
            "content":  ev.content,
            "metadata": {
                "company_id":      ev.company_id,
                "source_type":     ev.source_type.value,
                "signal_category": ev.signal_category.value,
                "dimension":       primary_dim,
                "confidence":      ev.confidence,
                "fiscal_year":     ev.fiscal_year or 0,
                "source_url":      ev.source_url  or "",
            },
        })

    indexed = retriever.index_documents(docs)
    logger.info("evidence_indexed", ticker=ticker, indexed=indexed)
    return indexed


async def main() -> None:
    retriever = HybridRetriever(persist_dir=CHROMA_PERSIST_DIR)

    async with CS2Client(base_url=CS3_BASE_URL) as client:
        total = 0
        for ticker, company_id in TARGET_COMPANIES.items():
            count = await index_company(ticker, company_id, client, retriever)
            total += count
            print(f"  {ticker}: {count} documents indexed")

    print(f"\nTotal indexed: {total} documents")
    print(f"ChromaDB location: {CHROMA_PERSIST_DIR}")


if __name__ == "__main__":
    asyncio.run(main())