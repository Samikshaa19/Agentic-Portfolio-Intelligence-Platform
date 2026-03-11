"""
Benchmark RAG pipeline latency to decide if SSE streaming is worth it.

Measures:
1. ChromaDB hybrid search (dense + sparse + RRF)
2. LLM synthesis time (Claude)
3. Total RAG pipeline latency

Usage:
    python scripts/benchmark_rag_latency.py
"""

import time
import asyncio
from typing import List, Dict, Any
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.retrieval.hybrid import HybridRetriever
from app.config import get_settings


def time_it(func_name: str):
    """Decorator to measure execution time."""
    def decorator(func):
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            result = func(*args, **kwargs)
            elapsed = time.perf_counter() - start
            print(f"  ⏱️  {func_name}: {elapsed:.3f}s")
            return result, elapsed
        return wrapper
    return decorator


def time_it_async(func_name: str):
    """Async version of time_it decorator."""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            start = time.perf_counter()
            result = await func(*args, **kwargs)
            elapsed = time.perf_counter() - start
            print(f"  ⏱️  {func_name}: {elapsed:.3f}s")
            return result, elapsed
        return wrapper
    return decorator


class RAGLatencyBenchmark:
    """Benchmark RAG pipeline latency."""

    def __init__(self, persist_dir: str = "./chroma_data"):
        self.retriever = HybridRetriever(persist_dir=persist_dir)
        self.settings = get_settings()

    @time_it("Dense search (ChromaDB + embedding)")
    def benchmark_dense_search(self, query: str, company_id: str, k: int = 10):
        """Measure dense (semantic) search latency."""
        filter_metadata = {"company_id": {"$eq": company_id}}
        return self.retriever.dense_retrieve(query, n=k, filter_metadata=filter_metadata)

    @time_it("Sparse search (BM25)")
    def benchmark_sparse_search(self, query: str, k: int = 10):
        """Measure sparse (keyword) search latency."""
        return self.retriever.sparse_retrieve(query, n=k)

    @time_it("Hybrid search (full pipeline)")
    def benchmark_hybrid_search(self, query: str, company_id: str, k: int = 10):
        """Measure full hybrid search with RRF fusion."""
        filter_metadata = {"company_id": {"$eq": company_id}}
        return self.retriever.retrieve(query, k=k, filter_metadata=filter_metadata)

    @time_it_async("LLM synthesis (Claude)")
    async def benchmark_llm_synthesis(self, query: str, context_chunks: List[str]):
        """Measure Claude response time for RAG synthesis."""
        try:
            from anthropic import AsyncAnthropic

            client = AsyncAnthropic(api_key=self.settings.ANTHROPIC_API_KEY)

            context_text = "\n\n".join(context_chunks[:5])
            prompt = f"""Based on the following evidence, answer the question concisely.

Evidence:
{context_text}

Question: {query}

Answer:"""

            start = time.perf_counter()
            message = await client.messages.create(
                model=self.settings.CLAUDE_MODEL,
                max_tokens=500,
                messages=[{"role": "user", "content": prompt}]
            )
            elapsed = time.perf_counter() - start

            return message.content[0].text, elapsed

        except Exception as e:
            print(f"  ❌ LLM synthesis failed: {e}")
            return None, 0

    async def run_full_rag_benchmark(self, query: str, company_id: str, k: int = 10):
        """Benchmark complete RAG pipeline."""
        print(f"\n{'='*70}")
        print(f"📊 FULL RAG PIPELINE BENCHMARK")
        print(f"{'='*70}")
        print(f"Query: {query}")
        print(f"Company ID: {company_id}")
        print(f"Top-k: {k}\n")

        total_start = time.perf_counter()

        # Step 1: Hybrid search
        print("1️⃣  Hybrid Search Phase")
        results, search_time = self.benchmark_hybrid_search(query, company_id, k)
        print(f"   → Found {len(results)} results\n")

        # Step 2: LLM synthesis
        if results:
            print("2️⃣  LLM Synthesis Phase")
            context_chunks = [r.content for r in results]
            response, llm_time = await self.benchmark_llm_synthesis(query, context_chunks)
            print(f"   → Generated {len(response) if response else 0} chars\n")
        else:
            llm_time = 0
            print("   ⚠️  No results to synthesize\n")

        total_time = time.perf_counter() - total_start

        # Summary
        print(f"{'='*70}")
        print(f"📈 SUMMARY")
        print(f"{'='*70}")
        print(f"  Search time:    {search_time:.3f}s ({search_time/total_time*100:.1f}%)")
        print(f"  LLM time:       {llm_time:.3f}s ({llm_time/total_time*100:.1f}%)")
        print(f"  TOTAL:          {total_time:.3f}s")
        print(f"\n  💡 SSE Recommendation:")

        if total_time < 2.0:
            print(f"     ❌ Skip SSE - Too fast ({total_time:.1f}s), not worth complexity")
        elif total_time < 5.0:
            print(f"     ⚠️  Maybe SSE - Borderline ({total_time:.1f}s), depends on UX needs")
        else:
            print(f"     ✅ USE SSE - Slow enough ({total_time:.1f}s) to benefit from streaming")

        print(f"{'='*70}\n")

        return {
            "search_time": search_time,
            "llm_time": llm_time,
            "total_time": total_time,
            "results_count": len(results)
        }

    def run_component_breakdown(self, query: str, company_id: str, k: int = 10):
        """Benchmark individual components."""
        print(f"\n{'='*70}")
        print(f"🔍 COMPONENT BREAKDOWN")
        print(f"{'='*70}\n")

        # Dense
        print("1️⃣  Dense Search (Semantic)")
        dense_results, dense_time = self.benchmark_dense_search(query, company_id, k)
        print(f"   → {len(dense_results)} results\n")

        # Sparse
        print("2️⃣  Sparse Search (BM25)")
        sparse_results, sparse_time = self.benchmark_sparse_search(query, k)
        print(f"   → {len(sparse_results)} results\n")

        # Hybrid
        print("3️⃣  Hybrid Search (Dense + Sparse + RRF)")
        hybrid_results, hybrid_time = self.benchmark_hybrid_search(query, company_id, k)
        print(f"   → {len(hybrid_results)} results\n")

        print(f"{'='*70}\n")


async def main():
    """Run benchmarks."""
    benchmark = RAGLatencyBenchmark()

    # Test queries
    queries = [
        ("What is the company's AI governance policy?", "Simple governance query"),
        ("Describe the AI technology stack, MLOps platforms, and deployment infrastructure", "Complex multi-aspect query"),
        ("talent", "Single keyword"),
    ]

    # Real company_id from your ChromaDB
    company_id = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"

    print("\n" + "="*70)
    print("🚀 RAG LATENCY BENCHMARK SUITE")
    print("="*70)
    print("\n⚠️  NOTE: Replace company_id in script with actual ID from your ChromaDB")
    print(f"   Current: {company_id}\n")

    # Component breakdown (first query only)
    benchmark.run_component_breakdown(queries[0][0], company_id, k=10)

    # Full RAG benchmarks
    results = []
    for query, description in queries:
        print(f"\n📝 Test: {description}")
        result = await benchmark.run_full_rag_benchmark(query, company_id, k=10)
        results.append((description, result))

    # Final summary
    print("\n" + "="*70)
    print("🎯 FINAL VERDICT")
    print("="*70)

    avg_total = sum(r["total_time"] for _, r in results) / len(results)
    avg_llm = sum(r["llm_time"] for _, r in results) / len(results)

    print(f"\nAverage timings across {len(queries)} queries:")
    print(f"  - Total RAG:    {avg_total:.3f}s")
    print(f"  - LLM only:     {avg_llm:.3f}s")
    print(f"  - Search only:  {avg_total - avg_llm:.3f}s")

    if avg_total >= 5.0:
        print(f"\n✅ RECOMMENDATION: Implement SSE streaming")
        print(f"   - RAG is slow enough ({avg_total:.1f}s) that users will appreciate real-time updates")
        print(f"   - Stream search results as they're found, then stream LLM tokens")
    elif avg_total >= 2.0:
        print(f"\n⚠️  RECOMMENDATION: Consider SSE for investment memos only")
        print(f"   - RAG is borderline ({avg_total:.1f}s)")
        print(f"   - Use SSE for long-form memo generation, skip for quick Q&A")
    else:
        print(f"\n❌ RECOMMENDATION: Skip SSE for now")
        print(f"   - RAG is fast ({avg_total:.1f}s), users won't notice")
        print(f"   - Focus on other features first")

    print("\n" + "="*70 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
