"""Simple RAG latency benchmark - measures if SSE is worth it."""

import time
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.retrieval.hybrid import HybridRetriever
from app.config import get_settings


async def benchmark_search_only(query: str, company_id: str):
    """Measure ChromaDB search time."""
    print("\n" + "="*70)
    print("BENCHMARK: ChromaDB Hybrid Search")
    print("="*70)
    print(f"Query: {query}")
    print(f"Company: {company_id}\n")

    retriever = HybridRetriever(persist_dir="./chroma_data")
    filter_metadata = {"company_id": {"$eq": company_id}}

    start = time.perf_counter()
    results = retriever.retrieve(query, k=10, filter_metadata=filter_metadata)
    search_time = time.perf_counter() - start

    print(f"Results found: {len(results)}")
    print(f"Search time: {search_time:.3f}s\n")

    return results, search_time


async def benchmark_llm_synthesis(query: str, context_chunks: list):
    """Measure Claude synthesis time."""
    print("\n" + "="*70)
    print("BENCHMARK: Claude LLM Synthesis")
    print("="*70)

    try:
        from anthropic import AsyncAnthropic
        settings = get_settings()

        client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

        context_text = "\n\n".join(context_chunks[:5])
        prompt = f"""Based on this evidence, answer the question.

Evidence:
{context_text}

Question: {query}

Answer concisely:"""

        start = time.perf_counter()
        message = await client.messages.create(
            model=settings.CLAUDE_MODEL,
            max_tokens=500,
            messages=[{"role": "user", "content": prompt}]
        )
        llm_time = time.perf_counter() - start

        response_text = message.content[0].text
        print(f"Response length: {len(response_text)} chars")
        print(f"LLM time: {llm_time:.3f}s")
        print(f"Tokens used: input={message.usage.input_tokens}, output={message.usage.output_tokens}\n")

        return response_text, llm_time

    except Exception as e:
        print(f"ERROR: {e}\n")
        return None, 0


async def full_rag_benchmark(query: str, company_id: str):
    """Complete RAG pipeline benchmark."""
    print("\n" + "="*70)
    print("FULL RAG PIPELINE BENCHMARK")
    print("="*70)

    total_start = time.perf_counter()

    # Step 1: Search
    results, search_time = await benchmark_search_only(query, company_id)

    # Step 2: LLM synthesis
    if results:
        context_chunks = [r.content for r in results]
        response, llm_time = await benchmark_llm_synthesis(query, context_chunks)
    else:
        llm_time = 0
        print("No results to synthesize\n")

    total_time = time.perf_counter() - total_start

    # Summary
    print("\n" + "="*70)
    print("RESULTS SUMMARY")
    print("="*70)
    print(f"Search time:   {search_time:.3f}s ({search_time/total_time*100:.1f}%)")
    print(f"LLM time:      {llm_time:.3f}s ({llm_time/total_time*100:.1f}%)")
    print(f"TOTAL TIME:    {total_time:.3f}s\n")

    # Recommendation
    print("SSE RECOMMENDATION:")
    if total_time < 2.0:
        print(f"  [X] SKIP SSE - Too fast ({total_time:.1f}s)")
        print(f"      Not worth the complexity")
    elif total_time < 5.0:
        print(f"  [?] MAYBE SSE - Borderline ({total_time:.1f}s)")
        print(f"      Good for memos, skip for quick queries")
    else:
        print(f"  [OK] USE SSE - Slow ({total_time:.1f}s)")
        print(f"       Users will appreciate streaming")

    print("="*70 + "\n")

    return {
        "search_time": search_time,
        "llm_time": llm_time,
        "total_time": total_time
    }


async def main():
    """Run benchmark."""
    company_id = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"

    # Test 1: Simple query
    result1 = await full_rag_benchmark(
        query="What is the company's AI governance policy?",
        company_id=company_id
    )

    # Test 2: Complex query
    result2 = await full_rag_benchmark(
        query="Describe the AI technology stack, MLOps platforms, and deployment infrastructure",
        company_id=company_id
    )

    # Final verdict
    avg_total = (result1["total_time"] + result2["total_time"]) / 2
    avg_llm = (result1["llm_time"] + result2["llm_time"]) / 2

    print("\n" + "="*70)
    print("FINAL VERDICT")
    print("="*70)
    print(f"Average RAG time:   {avg_total:.3f}s")
    print(f"Average LLM time:   {avg_llm:.3f}s")
    print(f"Average search:     {avg_total - avg_llm:.3f}s\n")

    if avg_total >= 5.0:
        print("[RECOMMENDATION] Implement SSE streaming")
        print("  - RAG is slow enough to benefit from real-time updates")
        print("  - Stream search results + LLM tokens")
    elif avg_total >= 2.0:
        print("[RECOMMENDATION] Use SSE for investment memos only")
        print("  - Borderline latency")
        print("  - Skip for quick Q&A, use for long-form generation")
    else:
        print("[RECOMMENDATION] Skip SSE for now")
        print("  - RAG is fast enough")
        print("  - Focus on other features")

    print("="*70 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
