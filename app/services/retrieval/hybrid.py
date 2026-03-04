"""
services/retrieval/hybrid.py
Member A — BM25 sparse indexing and retrieval
"""

import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from rank_bm25 import BM25Okapi
from dataclasses import dataclass
from typing import List, Dict, Any
from typing import Optional


@dataclass
class RetrievedDocument:
    doc_id: str
    content: str
    metadata: Dict[str, Any]
    score: float
    retrieval_method: str  


class HybridRetriever:

    def __init__(self, dense_weight: float = 0.6, sparse_weight: float = 0.4, rrf_k: int = 60,persist_dir: str = "./chroma_data",):
        # dense index setup (ChromaDB + SentenceTransformer)
        
        self._encoder   = SentenceTransformer("all-MiniLM-L6-v2")
        self._chroma    = chromadb.PersistentClient(
            path=persist_dir,
            settings=Settings(anonymized_telemetry=False),
        )
        self._collection = self._chroma.get_or_create_collection(
            name="pe_evidence",
            metadata={"hnsw:space": "cosine"},
        )

        # BM25 sparse index storage
        self.dense_weight  = dense_weight
        self.sparse_weight = sparse_weight
        self.rrf_k = rrf_k
        self._bm25     = None
        self._corpus   = []
        self._doc_ids  = []
        self._metadata = []

    def index_documents(self, documents: List[Dict[str, Any]]) -> int:
        contents  = [d["content"]          for d in documents]
        ids       = [d["doc_id"]           for d in documents]
        metadatas = [d.get("metadata", {}) for d in documents]

        # dense indexing (ChromaDB)
        
        embeddings = self._encoder.encode(contents).tolist()
        self._collection.add(
            ids=ids,
            embeddings=embeddings,
            documents=contents,
            metadatas=metadatas,
        )

        # Sparse indexing — extend corpus and rebuild BM25 index
        self._corpus.extend(contents)
        self._doc_ids.extend(ids)
        self._metadata.extend(metadatas)
        self._bm25 = BM25Okapi([text.lower().split() for text in self._corpus])

        return len(documents)

    def dense_retrieve(
        self,
        query: str,
        n: int,
        filter_metadata: Optional[Dict] = None,
    ) -> List[RetrievedDocument]:
        """
        semantic search using ChromaDB cosine similarity.
        Converts query to vector, finds top-n closest evidence chunks.
        Optionally filters by metadata (e.g. company_id, dimension).
        """
        query_embedding = self._encoder.encode(query).tolist()

        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=n,
            where=filter_metadata if filter_metadata else None,
        )

        return [
            RetrievedDocument(
                doc_id=results["ids"][0][i],
                content=results["documents"][0][i],
                metadata=results["metadatas"][0][i],
                score=1 - results["distances"][0][i],  # cosine similarity
                retrieval_method="dense",
            )
            for i in range(len(results["ids"][0]))
        ]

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