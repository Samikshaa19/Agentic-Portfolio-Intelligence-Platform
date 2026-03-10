
import asyncio
from app.services.workflows.ic_orchestrator import ICOrchestrator
from app.services.retrieval.hybrid import HybridRetriever

async def main():
    print("Starting IC Orchestrator test for JPM...")
    retriever = HybridRetriever()
    orch = ICOrchestrator(retriever=retriever)

    package = await orch.prepare_meeting(ticker="JPM")

    print(f"\nT1 PASS - IC package prepared")
    print(f"Company: {package.company.name} ({package.company.ticker})")
    print(f"Sector: {package.company.sector}")
    print(f"Strengths: {len(package.key_strengths)}")
    print(f"Risks: {len(package.key_risks)}")
    print(f"Dimensions justified: {len(package.dimension_justifications)}")

    print("\n=== SYSTEM FLOW ===")
    print("1. CS1 API provides company context (sector, industry)")
    print("2. CS3 API provides AI readiness scores across 7 dimensions")
    print("3. HybridRetriever searches ChromaDB for supporting evidence")
    print("4. LLM generates justifications for each dimension score")
    print("5. Strengths/risks identified based on scores and evidence")
    print("6. Final IC package ready for investment committee review")

if __name__ == "__main__":
    asyncio.run(main())
