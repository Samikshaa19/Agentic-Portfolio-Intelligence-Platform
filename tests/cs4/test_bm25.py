"""
tests/cs4/test_bm25.py

Run:
    poetry run pytest tests/cs4/test_bm25.py -v
"""

import pytest
from app.services.retrieval.hybrid import HybridRetriever


SAMPLE_DOCS = [
    {"doc_id": "d1", "content": "cloud infrastructure budget planning for AI workloads", "metadata": {"company_id": "c1"}},
    {"doc_id": "d2", "content": "leadership vision for digital transformation strategy", "metadata": {"company_id": "c1"}},
    {"doc_id": "d3", "content": "cloud computing costs and cloud budget management", "metadata": {"company_id": "c2"}},
]


class TestBM25Sparse:

    def setup_method(self):
        self.retriever = HybridRetriever()
        self.retriever.index_documents(SAMPLE_DOCS)

    def test_index_builds_bm25(self):
        assert self.retriever._bm25 is not None

    def test_corpus_stored_correctly(self):
        assert len(self.retriever._corpus) == 3
        assert len(self.retriever._doc_ids) == 3

    def test_sparse_retrieve_returns_results(self):
        results = self.retriever.sparse_retrieve("cloud budget", n=2)
        assert len(results) == 2

    def test_sparse_retrieve_keyword_match(self):
        results = self.retriever.sparse_retrieve("cloud budget", n=3)
        # d3 has "cloud" twice and "budget" — should rank highest
        assert results[0].doc_id == "d3"

    def test_sparse_retrieve_method_label(self):
        results = self.retriever.sparse_retrieve("cloud", n=1)
        assert results[0].retrieval_method == "sparse"

    def test_sparse_retrieve_no_index_returns_empty(self):
        empty_retriever = HybridRetriever()
        results = empty_retriever.sparse_retrieve("cloud", n=5)
        assert results == []