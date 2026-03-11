"""Quick script to check ChromaDB and get sample company IDs."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.retrieval.hybrid import HybridRetriever

retriever = HybridRetriever(persist_dir="./chroma_data")

# Get sample data
sample = retriever._collection.get(limit=10, include=["metadatas"])

if not sample["ids"]:
    print("[X] ChromaDB is empty! Index some documents first.")
    print("\n[!] Run evidence collection first:")
    print("   python scripts/collect_evidence.py --companies JPM --signals all")
else:
    print(f"[OK] Found {len(sample['ids'])} documents in ChromaDB\n")
    print("Sample company IDs:")

    company_ids = set()
    for meta in sample["metadatas"]:
        if "company_id" in meta:
            company_ids.add(meta["company_id"])

    for cid in list(company_ids)[:5]:
        print(f"  - {cid}")

    print(f"\n[!] Use any of these in benchmark_rag_latency.py")
    print(f"   Replace: company_id = '{list(company_ids)[0]}'")
