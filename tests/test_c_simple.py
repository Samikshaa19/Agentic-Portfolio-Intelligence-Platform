"""Simplified Member C Test - Only existing components"""
import asyncio
import httpx

BASE_URL = "http://localhost:8001"
JPM_ID = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"
passed = 0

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
            assert isinstance(data, list) and len(data) > 0
            print(f"T1 PASS - Search returns {len(data)} results")
            passed += 1
    except Exception as e:
        print(f"T1 FAIL - {e}")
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
        print(f"T2 FAIL - {e}")
        return

    # T3: IC Orchestrator
    try:
        from app.services.workflows.ic_orchestrator import ICOrchestrator
        orch = ICOrchestrator()
        package = await orch.prepare_meeting(ticker="JPM")
        assert "strengths" in package and "risks" in package
        print(f"T3 PASS - IC package with {len(package.get('strengths', []))} strengths, {len(package.get('risks', []))} risks")
        passed += 1
    except Exception as e:
        print(f"T3 FAIL - {e}")
        return

    print(f"\nTOTAL: {passed}/3 passed")

    if passed == 3:
        print("\n=== MEMBER C SYSTEM FLOW ===")
        print("1. Search API retrieves evidence chunks from ChromaDB by dimension")
        print("2. Multi-dimension search aggregates evidence across all 7 AI readiness areas")
        print("3. IC Orchestrator coordinates data gathering and analysis")
        print("4. Output: Investment Committee gets actionable strengths and risks")
        print("5. PE team reviews AI readiness before making investment decision")

if __name__ == "__main__":
    asyncio.run(main())
