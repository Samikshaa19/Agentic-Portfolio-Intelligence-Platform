"""
index_chromadb_complete.py

Complete ChromaDB indexing with ideal composition:
- 30-40%: CS2 Signals (EXTERNAL_SIGNALS)
- 40-50%: SEC Chunks (DOCUMENT_CHUNKS, optimized)
- 10-15%: Leadership Profiles (from signal metadata)
- 0-10%: Analyst Notes (manual submissions)

Target: 400-600 total docs, ~50-100MB
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.retrieval.hybrid import HybridRetriever
from app.services.retrieval.dimension_mapper import get_category_for_source, get_primary_dimension
from app.services.integration.cs2_client import SourceType
from app.services.collection.analyst_notes import AnalystNotesCollector
from app.services.snowflake import get_connection
from app.models.enums import SignalCategory

import structlog

logger = structlog.get_logger()

CHROMA_PERSIST_DIR = "./chroma_data"

ALL_DIMENSIONS = [
    "data_infrastructure",
    "ai_governance",
    "technology_stack",
    "talent",
    "leadership",
    "use_case_portfolio",
    "culture",
]


def get_companies_from_snowflake():
    """Fetch all companies from Snowflake."""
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
        return companies
        
    finally:
        cursor.close()
        conn.close()


def get_signals_for_company(company_id: str, ticker: str):
    """Fetch all signals for a company from Snowflake EXTERNAL_SIGNALS."""
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        query = """
            SELECT 
                ID,
                COMPANY_ID,
                SOURCE,
                CATEGORY,
                NORMALIZED_SCORE,
                RAW_VALUE,
                CONFIDENCE,
                SIGNAL_DATE,
                CREATED_AT
            FROM EXTERNAL_SIGNALS
            WHERE COMPANY_ID = %s
            ORDER BY CREATED_AT DESC
        """
        
        cursor.execute(query, (company_id,))
        results = cursor.fetchall()
        
        signals = []
        for row in results:
            signal = {
                "signal_id": row[0],
                "company_id": row[1],
                "source": row[2],
                "category": row[3],
                "normalized_score": row[4],
                "raw_value": row[5],
                "confidence": row[6],
                "signal_date": row[7],
                "created_at": row[8],
            }
            signals.append(signal)
        
        return signals
        
    finally:
        cursor.close()
        conn.close()


def build_content_from_signal(signal: dict, ticker: str) -> str:
    """Build searchable content from a signal."""
    source = signal.get("source", "unknown")
    category = signal.get("category", "unknown")
    score = signal.get("normalized_score", 0)
    raw_value = signal.get("raw_value", "")
    
    content = f"[{source.upper()}] Evidence for company {ticker}. "
    
    if raw_value:
        content += f"Observation: {raw_value}. "
    
    if score:
        content += f"Score: {score:.1f}/100. "
    
    content += f"Category: {category}."
    
    return content


def map_source_to_type(source_str: str) -> SourceType:
    """Map Snowflake source string to SourceType enum."""
    source_lower = source_str.lower().strip()
    
    mapping = {
        # Job postings
        "linkedin": SourceType.JOB_POSTING,
        "indeed": SourceType.JOB_POSTING,
        "linkedin_indeed": SourceType.JOB_POSTING,  # ✅ ADD THIS
        "job_posting": SourceType.JOB_POSTING,
        
        # SEC filings
        "sec_10k_item_1": SourceType.SEC_10K_ITEM_1,
        "sec_item_1_business": SourceType.SEC_10K_ITEM_1,  # ✅ ADD THIS
        
        "sec_10k_item_1a": SourceType.SEC_10K_ITEM_1A,
        "sec_item_1a_risk_factors": SourceType.SEC_10K_ITEM_1A,  # ✅ ADD THIS
        
        "sec_10k_item_7": SourceType.SEC_10K_ITEM_7,
        "sec_item_7_mda": SourceType.SEC_10K_ITEM_7,  # ✅ ADD THIS
        
        # Patents
        "google_patents": SourceType.PATENT_USPTO,
        "patent_uspto": SourceType.PATENT_USPTO,
        
        # Glassdoor
        "glassdoor": SourceType.GLASSDOOR_REVIEW,
        "glassdoor_review": SourceType.GLASSDOOR_REVIEW,
        
        # Board
        "board_composition": SourceType.BOARD_PROXY_DEF14A,
        "board_proxy_def14a": SourceType.BOARD_PROXY_DEF14A,
        
        # Leadership
        "leadership": SourceType.LEADERSHIP,
        "company_website": SourceType.LEADERSHIP,  # ✅ Already there
        
        # Digital presence
        "digital_presence": SourceType.DIGITAL_PRESENCE,
        "tech_stack_scrape": SourceType.DIGITAL_PRESENCE,  # ✅ Already there
    }
    
    return mapping.get(source_lower, SourceType.UNKNOWN)


def index_external_signals(retriever: HybridRetriever, companies: dict) -> int:
    """
    Index EXTERNAL_SIGNALS from Snowflake.
    
    This is your PRIMARY evidence source (30-40% of ChromaDB).
    """
    print("\n" + "=" * 70)
    print("STEP 1: INDEXING EXTERNAL_SIGNALS (CS2 Evidence)")
    print("=" * 70)
    
    total_indexed = 0
    
    for ticker, company_id in companies.items():
        print(f"\n📊 {ticker}...")
        
        signals = get_signals_for_company(company_id, ticker)
        
        if not signals:
            print(f"   ⚠️  No signals found")
            continue
        
        print(f"   Found {len(signals)} signals")
        
        docs = []
        for signal in signals:
            source_type = map_source_to_type(signal.get("source", ""))
            
            try:
                signal_cat = SignalCategory(signal.get("category", "").lower())
            except:
                signal_cat = get_category_for_source(source_type)
            
            try:
                primary_dim = get_primary_dimension(signal_cat).value
            except:
                primary_dim = "data_infrastructure"
            
            content = build_content_from_signal(signal, ticker)
            
            docs.append({
                "doc_id": signal["signal_id"],
                "content": content,
                "metadata": {
                    "company_id": company_id,
                    "ticker": ticker,
                    "source_type": source_type.value,
                    "signal_category": signal_cat.value,
                    "dimension": primary_dim,
                    "confidence": float(signal.get("confidence") or 0.7),
                    "signal_date": str(signal.get("signal_date", "")),
                    "normalized_score": float(signal.get("normalized_score") or 0),
                },
            })
        
        indexed = retriever.index_documents(docs)
        total_indexed += indexed
        print(f"   ✅ Indexed {indexed} documents")
    
    print(f"\n✅ Total CS2 signals indexed: {total_indexed}")
    return total_indexed


def index_sec_chunks(retriever: HybridRetriever, companies: dict) -> int:
    """
    Index SEC filing chunks (40-50% of ChromaDB).
    
    OPTIMIZED: 10 chunks per dimension (not 20), size-filtered.
    """
    print("\n" + "=" * 70)
    print("STEP 2: INDEXING SEC CHUNKS")
    print("=" * 70)
    
    collector = AnalystNotesCollector(retriever)
    total_indexed = 0
    
    for ticker, company_id in companies.items():
        company_total = 0
        
        for dim in ALL_DIMENSIONS:
            note_ids = collector.load_from_sec_filings(
                ticker=ticker,
                company_id=company_id,
                dimension=dim,
                assessor="indexer",
            )
            company_total += len(note_ids)
            total_indexed += len(note_ids)
            
            if note_ids:
                print(f"  {ticker} / {dim}: {len(note_ids)} chunks")
        
        print(f"  {ticker} total: {company_total} SEC chunks")
    
    print(f"\n✅ Total SEC chunks indexed: {total_indexed}")
    return total_indexed


def index_leadership_profiles(retriever: HybridRetriever, companies: dict) -> int:
    """
    Index leadership profiles (10-15% of ChromaDB).
    
    Extracts executive data from EXTERNAL_SIGNALS metadata.
    """
    print("\n" + "=" * 70)
    print("STEP 3: INDEXING LEADERSHIP PROFILES")
    print("=" * 70)
    
    collector = AnalystNotesCollector(retriever)
    total_indexed = 0
    
    for ticker, company_id in companies.items():
        exec_ids = collector.load_from_leadership_signals(
            ticker=ticker,
            company_id=company_id,
            assessor="indexer",
        )
        
        if exec_ids:
            total_indexed += len(exec_ids)
            print(f"  {ticker}: {len(exec_ids)} executives")
    
    print(f"\n✅ Total leadership profiles indexed: {total_indexed}")
    return total_indexed


def main():
    """Complete indexing pipeline."""
    
    print("\n" + "=" * 70)
    print("COMPLETE CHROMADB INDEXING - OPTIMIZED COMPOSITION")
    print("=" * 70)
    
    # Get all companies
    print("\n📊 Fetching companies from Snowflake...")
    companies = get_companies_from_snowflake()
    print(f"✅ Found {len(companies)} companies")
    
    # Initialize retriever
    retriever = HybridRetriever(persist_dir=CHROMA_PERSIST_DIR)
    
    # Index in phases
    cs2_count = index_external_signals(retriever, companies)
    sec_count = index_sec_chunks(retriever, companies)
    leadership_count = index_leadership_profiles(retriever, companies)
    
    total = cs2_count + sec_count + leadership_count
    
    # Summary
    print("\n" + "=" * 70)
    print("✅ INDEXING COMPLETE")
    print("=" * 70)
    print(f"\nComposition:")
    print(f"  CS2 Signals:        {cs2_count:4d} docs ({cs2_count/total*100:5.1f}%)")
    print(f"  SEC Chunks:         {sec_count:4d} docs ({sec_count/total*100:5.1f}%)")
    print(f"  Leadership:         {leadership_count:4d} docs ({leadership_count/total*100:5.1f}%)")
    print(f"  Analyst Notes:         0 docs (manual submissions)")
    print(f"  ─────────────────────────────")
    print(f"  TOTAL:              {total:4d} docs")
    
    print(f"\nChromaDB location: {CHROMA_PERSIST_DIR}")
    print(f"\n💡 Next steps:")
    print(f"  1. Verify: python check_chromadb_summary.py")
    print(f"  2. Upload: python sync_chromadb.py upload")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    main()