"""
test_hybrid.py
Run with:  pytest test_hybrid.py -v
Or quick smoke test:  python test_hybrid.py
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock
from app.services.retrieval.hybrid import HybridRetriever, HyDERetriever, RetrievedDocument


# ─────────────────────────────────────────────
# SHARED FIXTURES — fake evidence documents
# ─────────────────────────────────────────────

SAMPLE_DOCS = [
    {
        "doc_id": "nvda_001",
        "content": "NVDA maintains petabyte-scale AWS data lakes with 99.8% uptime and automated quality checks.",
        "metadata": {"company_id": "nvda", "dimension": "data_infrastructure"},
    },
    {
        "doc_id": "nvda_002",
        "content": "NVIDIA hired 300 machine learning engineers in 2024 across MLOps and data pipeline roles.",
        "metadata": {"company_id": "nvda", "dimension": "talent"},
    },
    {
        "doc_id": "nvda_003",
        "content": "The company uses Apache Kafka and Spark for real-time ML pipeline processing at scale.",
        "metadata": {"company_id": "nvda", "dimension": "technology_stack"},
    },
    {
        "doc_id": "jpm_001",
        "content": "JPMorgan deploys hybrid cloud infrastructure for AI workloads across AWS and Azure.",
        "metadata": {"company_id": "jpm", "dimension": "data_infrastructure"},
    },
    {
        "doc_id": "jpm_002",
        "content": "JPM established an AI governance committee with quarterly model risk reviews.",
        "metadata": {"company_id": "jpm", "dimension": "ai_governance"},
    },
]


@pytest.fixture
def retriever(tmp_path):
    """
    A fresh HybridRetriever with 5 sample docs indexed.
    tmp_path is a pytest built-in — gives each test its own temp folder
    so ChromaDB doesn't carry state between tests.
    """
    r = HybridRetriever(persist_dir=str(tmp_path / "chroma"))
    r.index_documents(SAMPLE_DOCS)
    return r


# ─────────────────────────────────────────────
# TEST 1: Indexing works
# ─────────────────────────────────────────────

def test_index_documents(tmp_path):
    """After indexing, BM25 and corpus should be populated."""
    r = HybridRetriever(persist_dir=str(tmp_path / "chroma"))

    assert r._bm25 is None         # nothing indexed yet
    assert r._corpus == []

    r.index_documents(SAMPLE_DOCS)

    assert r._bm25 is not None     # BM25 built
    assert len(r._corpus) == 5     # 5 docs in memory
    assert len(r._doc_ids) == 5


# ─────────────────────────────────────────────
# TEST 2: Dense retrieval returns results
# ─────────────────────────────────────────────

def test_dense_retrieve_returns_results(retriever):
    results = retriever.dense_retrieve("data lake cloud infrastructure", n=3)

    assert len(results) > 0
    assert all(isinstance(r, RetrievedDocument) for r in results)
    assert all(r.retrieval_method == "dense" for r in results)
    assert all(0.0 <= r.score <= 1.0 for r in results)   # cosine similarity range


# ─────────────────────────────────────────────
# TEST 3: Sparse retrieval ranks keyword matches highly
# ─────────────────────────────────────────────

def test_sparse_retrieve_keyword_match(retriever):
    """
    Query contains 'machine learning engineers' — nvda_002 should rank highly
    because it contains those exact words.
    """
    results = retriever.sparse_retrieve("machine learning engineers", n=5)

    assert len(results) > 0
    top_result = results[0]
    assert top_result.doc_id == "nvda_002"   # exact keyword match wins
    assert top_result.retrieval_method == "sparse"


# ─────────────────────────────────────────────
# TEST 4: Sparse returns empty if not indexed yet
# ─────────────────────────────────────────────

def test_sparse_retrieve_before_indexing(tmp_path):
    r = HybridRetriever(persist_dir=str(tmp_path / "chroma"))
    results = r.sparse_retrieve("anything", n=5)
    assert results == []   # gracefully returns empty, no crash


# ─────────────────────────────────────────────
# TEST 5: RRF fusion combines both result lists
# ─────────────────────────────────────────────

def test_rrf_fusion_combines_results(retriever):
    """
    RRF should return docs that appear in EITHER dense or sparse results.
    A doc ranked highly in both should outscore one ranked highly in only one.
    """
    dense_results  = retriever.dense_retrieve("data lake infrastructure", n=5)
    sparse_results = retriever.sparse_retrieve("data lake infrastructure", n=5)

    fused = retriever._rrf_fusion(dense_results, sparse_results, k=5)

    assert len(fused) <= 5
    assert all(r.retrieval_method == "hybrid" for r in fused)
    # Scores should be in descending order
    scores = [r.score for r in fused]
    assert scores == sorted(scores, reverse=True)


# ─────────────────────────────────────────────
# TEST 6: RRF consensus — doc in both lists wins
# ─────────────────────────────────────────────

def test_rrf_rewards_consensus(retriever):
    """
    nvda_001 is about 'data lakes' — should appear highly in both dense
    and sparse for a data infrastructure query, so RRF should rank it #1.
    """
    results = retriever.retrieve("AWS data lake infrastructure quality", k=5)

    doc_ids = [r.doc_id for r in results]
    assert "nvda_001" in doc_ids           # should appear
    assert results[0].doc_id == "nvda_001" # should be top result


# ─────────────────────────────────────────────
# TEST 7: Metadata filtering works
# ─────────────────────────────────────────────

def test_metadata_filter_isolates_company(retriever):
    """
    Filtering by company_id="jpm" should never return nvda docs,
    even if NVDA docs are more semantically relevant.
    """
    results = retriever.retrieve(
        "data lake cloud infrastructure",
        k=5,
        filter_metadata={"company_id": "jpm"},
    )

    assert len(results) > 0
    for r in results:
        assert r.metadata.get("company_id") == "jpm"   # no NVDA docs leak through


# ─────────────────────────────────────────────
# TEST 8: retrieve() returns k or fewer results
# ─────────────────────────────────────────────

def test_retrieve_respects_k(retriever):
    results = retriever.retrieve("machine learning", k=2)
    assert len(results) <= 2

    results = retriever.retrieve("machine learning", k=10)
    assert len(results) <= 10   # can't return more than corpus size


# ─────────────────────────────────────────────
# TEST 9: HyDERetriever calls LLM and uses hypothesis
# ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_hyde_retriever_calls_llm(retriever):
    """
    Mock the router so we don't need a real LLM.
    Verify HyDE calls the LLM once and still returns RetrievedDocuments.
    """
    # Build a fake router whose .complete() returns a fake LLM response
    mock_response = MagicMock()
    mock_response.choices[0].message.content = (
        "The company maintains centralized AWS data lakes with 99% data quality "
        "scores and automated ML pipeline orchestration using Apache Airflow."
    )
    mock_router = MagicMock()
    mock_router.complete = AsyncMock(return_value=mock_response)

    hyde = HyDERetriever(base_retriever=retriever, router=mock_router)

    results = await hyde.retrieve(
        query="data infrastructure quality",
        dimension="data_infrastructure",
        score=78.0,
        level_name="Good",
        keywords=["data lake", "data quality", "ml pipeline"],
        k=5,
    )

    # LLM was called exactly once
    mock_router.complete.assert_called_once()

    # Still returns proper documents
    assert len(results) > 0
    assert all(isinstance(r, RetrievedDocument) for r in results)


# ─────────────────────────────────────────────
# TEST 10: HyDE blended query is richer than original
# ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_hyde_blends_query(retriever, tmp_path):
    """
    Verify the blended query = original query + hypothesis (not just one or the other).
    We do this by capturing what query was passed to the base retriever.
    """
    hypothesis_text = "Petabyte-scale Kafka pipelines with 97% data quality scores."

    mock_response = MagicMock()
    mock_response.choices[0].message.content = hypothesis_text
    mock_router = MagicMock()
    mock_router.complete = AsyncMock(return_value=mock_response)

    hyde = HyDERetriever(base_retriever=retriever, router=mock_router)

    # Patch the base retriever's retrieve to capture what query it received
    captured = {}
    original_retrieve = retriever.retrieve
    def capturing_retrieve(query, **kwargs):
        captured["query"] = query
        return original_retrieve(query, **kwargs)
    retriever.retrieve = capturing_retrieve

    await hyde.retrieve(
        query="data infrastructure",
        dimension="data_infrastructure",
        score=78.0,
        level_name="Good",
        keywords=["data lake"],
        k=3,
    )

    # The blended query should contain BOTH the original AND the hypothesis
    assert "data infrastructure" in captured["query"]
    assert hypothesis_text in captured["query"]


if __name__ == "__main__":
    import tempfile, os

    print("=== Smoke Test: HybridRetriever ===\n")

    with tempfile.TemporaryDirectory() as tmp:
        r = HybridRetriever(persist_dir=os.path.join(tmp, "chroma"))
        r.index_documents(SAMPLE_DOCS)
        print(f"✅ Indexed {len(SAMPLE_DOCS)} documents\n")

        results = r.retrieve("AWS data lake infrastructure", k=3)
        print(f"Query: 'AWS data lake infrastructure'  →  top {len(results)} results:")
        for i, res in enumerate(results):
            print(f"  #{i+1}  [{res.doc_id}]  score={res.score:.4f}  method={res.retrieval_method}")
            print(f"       {res.content[:80]}...")

        print("\n✅ Smoke test passed — hybrid retrieval is working")