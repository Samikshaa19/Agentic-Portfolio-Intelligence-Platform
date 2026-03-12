"""
Fetches CS2 evidence for target companies from the CS3 API
and indexes it into ChromaDB for use by the IC Orchestrator.

MODIFIED: Gets companies from Snowflake instead of hardcoded list
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.integration.cs2_client import CS2Client
from app.services.retrieval.hybrid import HybridRetriever
from app.services.retrieval.dimension_mapper import get_category_for_source
from app.services.collection.analyst_notes import AnalystNotesCollector
from app.services.retrieval.dimension_mapper import get_category_for_source, get_primary_dimension
from app.services.snowflake import get_connection  # ← ADDED

import structlog

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# MODIFIED: Fetch companies from Snowflake instead of hardcoding
# ---------------------------------------------------------------------------

def get_companies_from_snowflake():
    """Fetch all companies from Snowflake COMPANIES table."""
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        query = """
            SELECT TICKER, ID 
            FROM COMPANIES 
            WHERE TICKER IS NOT NULL 
            AND ID IS NOT NULL
            ORDER BY TICKER
        """
        
        cursor.execute(query)
        results = cursor.fetchall()
        
        companies = {row[0]: row[1] for row in results}
        print(f"✅ Found {len(companies)} companies in Snowflake")
        
        return companies
        
    finally:
        cursor.close()
        conn.close()


CHROMA_PERSIST_DIR = str(Path(__file__).parent.parent / "chroma_data")
CS3_BASE_URL       = "http://localhost:8000"

ALL_DIMENSIONS = [
    "data_infrastructure",
    "ai_governance",
    "technology_stack",
    "talent",
    "leadership",
    "use_case_portfolio",
    "culture",
]


# ---------------------------------------------------------------------------
# Main indexing function (UNCHANGED from your original)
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
            signal_cat = get_category_for_source(ev.source_type)
            primary_dim = get_primary_dimension(signal_cat).value
        except Exception:
            primary_dim = "data_infrastructure"

        docs.append({
            "doc_id":   ev.evidence_id,
            "content":  ev.content,
            "metadata": {
                "company_id":      ev.company_id,
                "ticker":          ticker,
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


def index_sec_chunks(retriever: HybridRetriever, companies: dict) -> None:
    """Index real SEC filing chunks for all companies and dimensions."""
    collector = AnalystNotesCollector(retriever)

    for ticker, company_id in companies.items():
        for dim in ALL_DIMENSIONS:
            note_ids = collector.load_from_sec_filings(
                ticker=ticker,
                company_id=company_id,
                dimension=dim,
                assessor="indexer",
            )
            print(f"  {ticker} / {dim}: {len(note_ids)} SEC chunks indexed")

        # Also index leadership profiles
        exec_ids = collector.load_from_leadership_signals(
            ticker=ticker,
            company_id=company_id,
            assessor="indexer",
        )
        print(f"  {ticker} / leadership profiles: {len(exec_ids)} executives indexed")


async def main() -> None:
    retriever = HybridRetriever(persist_dir=CHROMA_PERSIST_DIR)

    # MODIFIED: Get companies from Snowflake
    TARGET_COMPANIES = get_companies_from_snowflake()

    # Step 1: Index CS2 signals from API (UNCHANGED)
    print("\n=== Step 1: Indexing CS2 signals ===")
    async with CS2Client(base_url=CS3_BASE_URL) as client:
        total = 0
        for ticker, company_id in TARGET_COMPANIES.items():
            count = await index_company(ticker, company_id, client, retriever)
            total += count
            print(f"  {ticker}: {count} documents indexed")
    print(f"CS2 total indexed: {total} documents")

    # Step 2: Index real SEC filing chunks (UNCHANGED)
    print("\n=== Step 2: Indexing SEC filing chunks ===")
    index_sec_chunks(retriever, TARGET_COMPANIES)

    print(f"\nAll done. ChromaDB location: {CHROMA_PERSIST_DIR}")


if __name__ == "__main__":
    asyncio.run(main())