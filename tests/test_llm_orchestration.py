"""
Real data test for LLM orchestration (Member C).
Makes ONE real LLM call — costs money, run once only.

Prerequisites:
    1. API key in .env (ANTHROPIC_API_KEY or OPENAI_API_KEY)
    2. Server running: python -m uvicorn app.main:app --port 8000
    3. Run: python test_llm_orchestration_real.py
"""

import asyncio
import sys
from dotenv import load_dotenv
load_dotenv()

sys.path.insert(0, ".")

from app.services.integration.cs2_client import CS2Client
from app.services.retrieval.hybrid import HybridRetriever
from app.services.justification.generate_justification import generate_justification

JPM_COMPANY_ID = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"
PERSIST_DIR    = "./chroma_data_real_test"


async def run() -> None:

    print("\n" + "=" * 60)
    print("Step 1: Fetch JPM evidence from CS3 API")
    print("=" * 60)

    async with CS2Client(base_url="http://localhost:8000") as client:
        evidence = await client.get_evidence(JPM_COMPANY_ID)

    print(f"Evidence items fetched: {len(evidence)}")
    for ev in evidence:
        print(f"  {ev.source_type.value:25} category={ev.signal_category.value}")

    print("\n" + "=" * 60)
    print("Step 2: Index evidence into ChromaDB")
    print("=" * 60)

    retriever = HybridRetriever(persist_dir=PERSIST_DIR)

    docs = [
        {
            "doc_id":   ev.evidence_id,
            "content":  ev.content,
            "metadata": {
                "company_id":  ev.company_id,   # UUID string
                "source_type": ev.source_type.value,
                "dimension":   "ai_governance",
                "confidence":  ev.confidence,
            },
        }
        for ev in evidence
    ]

    count = retriever.index_documents(docs)
    print(f"Indexed {count} documents into ChromaDB")

    print("\n" + "=" * 60)
    print("Step 3: Generate justification (ONE LLM call)")
    print("=" * 60)

    result = await generate_justification(
        company_id=JPM_COMPANY_ID,   # UUID matches what's stored in ChromaDB
        dimension="ai_governance",
        score=65.0,
        level=4,
        level_name="Good",
        rubric_criteria=(
            "Strong cybersecurity policies, AI risk oversight, "
            "board-level governance, regulatory compliance framework."
        ),
        rubric_keywords=[
            "cybersecurity", "data privacy", "risk oversight",
            "regulatory", "board", "governance"
        ],
        retriever=retriever,
        gaps=[
            "No explicit AI ethics policy documented",
            "No model risk management framework found",
        ],
        evidence_strength="moderate",
    )

    print("\n" + "=" * 60)
    print("RESULT")
    print("=" * 60)
    print(f"Company:    {result.company_id}")
    print(f"Dimension:  {result.dimension}")
    print(f"Score:      {result.score}/100")
    print(f"Level:      {result.level} - {result.level_name}")
    print(f"Evidence:   {len(result.cited_evidence)} items cited")
    print(f"Gaps:       {len(result.gaps)}")
    print(f"Strength:   {result.evidence_strength}")
    print(f"\nGenerated Summary:\n{'-' * 40}")
    print(result.summary)
    print("-" * 40)


if __name__ == "__main__":
    asyncio.run(run())