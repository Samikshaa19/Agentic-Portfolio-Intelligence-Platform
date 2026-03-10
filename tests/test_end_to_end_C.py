"""Member C CS4 End-to-End Test Suite"""
import asyncio
import httpx
from app.services.retrieval.hybrid import HybridRetriever
from app.services.llm.dimension_mapper import DimensionMapper
from app.services.llm.litellm_router import LiteLLMRouter, TaskType
from app.services.integration.cs2_client import CS2Client
from app.services.workflows.analyst_notes_collector import AnalystNotesCollector
from app.services.workflows.justification_gap_analysis import generate_justification
from app.services.workflows.ic_orchestrator import ICOrchestrator
from app.models.signals import SignalCategory
from app.models.dimensions import Dimension

BASE_URL = "http://localhost:8000"
JPM_ID = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"
CAT_ID = "c1a3b2f4-1111-4a8c-9c01-000000000001"

passed = 0
total = 10

async def main():
    global passed

    # T1: Search API
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{BASE_URL}/api/v1/search", params={
                "query": "AI strategy", "company_id": JPM_ID,
                "dimension": "leadership", "top_k": 3
            }, timeout=30.0)
            data = r.json()
            assert isinstance(data, list) and len(data) > 0 and "content" in data[0]
            print(f"T1 PASS - Search returns {len(data)} leadership chunks for JPM")
            passed += 1
    except Exception as e:
        print(f"T1 FAIL - {str(e)}")
        return

    # T2: Search all dimensions
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(f"{BASE_URL}/api/v1/search/dimensions", params={
                "query": "AI governance", "company_id": JPM_ID, "top_k": 2
            }, timeout=30.0)
            data = r.json()
            assert isinstance(data, dict) and len(data) == 7
            print(f"T2 PASS - All 7 dimensions returned")
            passed += 1
    except Exception as e:
        print(f"T2 FAIL - {str(e)}")
        return

    # T3: HybridRetriever
    try:
        retriever = HybridRetriever()
        test_doc = {"doc_id": "test123", "content": "test content", "metadata": {}}
        retriever.index_documents([test_doc], company_id="TEST")
        results = retriever.retrieve("test content", company_id="TEST", top_k=1)
        assert len(results) > 0 and results[0]["doc_id"] == "test123"
        print(f"T3 PASS - HybridRetriever indexed and retrieved test doc")
        passed += 1
    except Exception as e:
        print(f"T3 FAIL - {str(e)}")
        return

    # T4: DimensionMapper
    try:
        mapper = DimensionMapper()
        weights = mapper.get_dimension_weights(SignalCategory.TECHNOLOGY_HIRING)
        assert isinstance(weights, dict) and Dimension.TALENT in weights
        print(f"T4 PASS - DimensionMapper returned weights for {len(weights)} dimensions")
        passed += 1
    except Exception as e:
        print(f"T4 FAIL - {str(e)}")
        return

    # T5: LiteLLM Router
    try:
        router = LiteLLMRouter()
        response = await router.complete(
            TaskType.CHAT_RESPONSE,
            [{"role": "user", "content": "hi"}]
        )
        assert response and len(response) > 0
        print(f"T5 PASS - LiteLLM router completed chat task")
        passed += 1
    except Exception as e:
        print(f"T5 FAIL - {str(e)}")
        return

    # T6: CS2Client
    try:
        cs2 = CS2Client(base_url=BASE_URL)
        signals = await cs2.fetch_signals(JPM_ID)
        assert len(signals) > 0
        print(f"T6 PASS - CS2Client fetched {len(signals)} signals for JPM")
        passed += 1
    except Exception as e:
        print(f"T6 FAIL - {str(e)}")
        return

    # T7: AnalystNotesCollector - SEC filings
    try:
        collector = AnalystNotesCollector()
        notes = await collector.load_from_sec_filings(
            ticker="JPM", company_id=JPM_ID,
            dimension="leadership", assessor="test"
        )
        assert isinstance(notes, list) and len(notes) > 0
        print(f"T7 PASS - AnalystNotesCollector loaded {len(notes)} notes from SEC filings")
        passed += 1
    except Exception as e:
        print(f"T7 FAIL - {str(e)}")
        return

    # T8: load_from_leadership_signals
    try:
        collector = AnalystNotesCollector()
        notes = await collector.load_from_leadership_signals(
            ticker="JPM", company_id=JPM_ID, assessor="test"
        )
        assert isinstance(notes, list)
        print(f"T8 PASS - Leadership signals loaded {len(notes)} notes")
        passed += 1
    except Exception as e:
        print(f"T8 FAIL - {str(e)}")
        return

    # T9: generate_justification
    try:
        result = await generate_justification(
            company_id=JPM_ID, dimension="leadership",
            score=72.0, level=4, level_name="Good"
        )
        assert result.summary and len(result.summary) > 0
        print(f"T9 PASS - Justification generated with {len(result.summary)} char summary")
        passed += 1
    except Exception as e:
        print(f"T9 FAIL - {str(e)}")
        return

    # T10: IC Orchestrator
    try:
        orch = ICOrchestrator()
        package = await orch.prepare_meeting(company_id=JPM_ID)
        assert "strengths" in package and "risks" in package and "justifications" in package
        print(f"T10 PASS - IC package prepared with {len(package['strengths'])} strengths, {len(package['risks'])} risks")
        passed += 1
    except Exception as e:
        print(f"T10 FAIL - {str(e)}")
        return

    print(f"\nTOTAL: {passed}/10 passed")

    # Summary
    if passed == 10:
        print("\n=== MEMBER C SYSTEM FLOW ===")
        print("1. Search API retrieves relevant evidence chunks from ChromaDB by dimension")
        print("2. HybridRetriever combines semantic and keyword search for best matches")
        print("3. DimensionMapper translates external signals into 7 AI readiness dimensions")
        print("4. LiteLLM Router sends tasks to appropriate Claude models (Haiku/Sonnet)")
        print("5. CS2Client fetches real-time signals (hiring, tech stack, news) from CS2 API")
        print("6. AnalystNotesCollector aggregates evidence from SEC filings and signals")
        print("7. Justification engine generates plain English explanations for each score")
        print("8. IC Orchestrator coordinates all services to build the final package")
        print("9. Output: Investment Committee gets 7-dimension scores with evidence")
        print("10. PE team reviews AI readiness risks/strengths before making deal decision")

if __name__ == "__main__":
    asyncio.run(main())
