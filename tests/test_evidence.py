import asyncio
from app.services.workflows.ic_orchestrator import ICOrchestrator
from app.services.retrieval.hybrid import HybridRetriever

async def main():
    r = HybridRetriever()
    o = ICOrchestrator(retriever=r)
    p = await o.prepare_meeting(ticker='JPM')

    print(f'\nRESULTS:')
    print(f'Strengths: {len(p.key_strengths)}')
    print(f'Risks: {len(p.key_risks)}')
    print(f'Evidence used: {p.total_evidence_count}')

    if p.key_strengths:
        print('\nStrengths:')
        for s in p.key_strengths:
            print(f'  • {s}')

    print(f'\nRecommendation: {p.recommendation}')

if __name__ == '__main__':
    asyncio.run(main())
