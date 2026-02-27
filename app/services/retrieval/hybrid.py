"""
services/retrieval/hybrid.py
Member A — BM25 sparse indexing and retrieval
"""

from rank_bm25 import BM25Okapi
from dataclasses import dataclass
from typing import List, Dict, Any


@dataclass
class RetrievedDocument:
    doc_id: str
    content: str
    metadata: Dict[str, Any]
    score: float
    retrieval_method: str  # "dense", "sparse", or "hybrid"


class HybridRetriever:

    def __init__(self, dense_weight: float = 0.6, sparse_weight: float = 0.4, rrf_k: int = 60):
        # Member C: dense index setup (ChromaDB + SentenceTransformer)
        # ...

        # BM25 sparse index storage
        self._bm25     = None
        self._corpus   = []
        self._doc_ids  = []
        self._metadata = []

    def index_documents(self, documents: List[Dict[str, Any]]) -> int:
        contents  = [d["content"]          for d in documents]
        ids       = [d["doc_id"]           for d in documents]
        metadatas = [d.get("metadata", {}) for d in documents]

        # Member C: dense indexing (ChromaDB)
        # ...

        # Sparse indexing — extend corpus and rebuild BM25 index
        self._corpus.extend(contents)
        self._doc_ids.extend(ids)
        self._metadata.extend(metadatas)
        self._bm25 = BM25Okapi([text.lower().split() for text in self._corpus])

        return len(documents)

    def sparse_retrieve(self, query: str, n: int) -> List[RetrievedDocument]:
        """Return top-n documents scored by BM25 keyword match."""
        if self._bm25 is None:
            return []

        scores = self._bm25.get_scores(query.lower().split())
        top_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:n]

        return [
            RetrievedDocument(
                doc_id=self._doc_ids[i],
                content=self._corpus[i],
                metadata=self._metadata[i],
                score=float(scores[i]),
                retrieval_method="sparse",
            )
            for i in top_indices
        ]