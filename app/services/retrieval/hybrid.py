import chromadb
from chromadb.config import Settings
from sentence_transformers import SentenceTransformer
from rank_bm25 import BM25Okapi
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from collections import defaultdict
import gc
import time
import hashlib


def _matches_metadata_filter(metadata: dict, filter_metadata: dict) -> bool:
    """
    Check whether document metadata satisfies a ChromaDB-style filter.
    Handles $and operator and $eq operator so BM25 sparse results can be
    filtered with the same syntax used for the ChromaDB dense leg.
    """
    if "$and" in filter_metadata:
        return all(_matches_metadata_filter(metadata, cond) for cond in filter_metadata["$and"])
    for key, val in filter_metadata.items():
        if isinstance(val, dict):
            if "$eq" in val and metadata.get(key) != val["$eq"]:
                return False
        else:
            if metadata.get(key) != val:
                return False
    return True


def _generate_content_based_id(content: str, metadata: Dict[str, Any]) -> str:
    """
    Generate deterministic ID from content fingerprint.

    WHY: Prevents duplicate indexing of identical evidence.
         Same content + company + source = same ID every time.

    Args:
        content: The evidence text
        metadata: Must contain company_id and source_type

    Returns:
        MD5 hash (32 char hex string)
    """
    company_id = metadata.get("company_id", "")
    source_type = metadata.get("source_type", "")

    # Create fingerprint from content + identifying metadata
    fingerprint = f"{content}::{company_id}::{source_type}"

    return hashlib.md5(fingerprint.encode("utf-8")).hexdigest()


@dataclass
class RetrievedDocument:
    doc_id: str
    content: str
    metadata: Dict[str, Any]
    score: float
    retrieval_method: str  


class HybridRetriever:

    def __init__(self, dense_weight: float = 0.6, sparse_weight: float = 0.4, rrf_k: int = 60,persist_dir: str = "./chroma_data",):
        import logging
        _log = logging.getLogger(__name__)

        # dense index setup (ChromaDB + SentenceTransformer)
        try:
            # Pass device='cpu' explicitly to avoid PyTorch 2.x meta-tensor error:
            # "Cannot copy out of meta tensor; no data!"
            self._encoder = SentenceTransformer("all-MiniLM-L6-v2", device="cpu")
        except Exception as e:
            _log.error(f"HybridRetriever: SentenceTransformer load failed: {e}")
            raise RuntimeError(f"SentenceTransformer initialization failed: {e}") from e

        try:
            self._chroma = chromadb.PersistentClient(
                path=persist_dir,
                settings=Settings(anonymized_telemetry=False),
            )
            self._collection = self._chroma.get_or_create_collection(
                name="pe_evidence",
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as e:
            _log.error(f"HybridRetriever: ChromaDB init failed at '{persist_dir}': {e}")
            raise RuntimeError(f"ChromaDB initialization failed at '{persist_dir}': {e}") from e

        # BM25 sparse index storage
        self.dense_weight  = dense_weight
        self.sparse_weight = sparse_weight
        self.rrf_k = rrf_k
        self._bm25     = None
        self._corpus   = []
        self._doc_ids  = []
        self._metadata = []
        try:
            existing = self._collection.get(include=["documents", "metadatas"])
            if existing["documents"]:
                self._corpus   = existing["documents"]
                self._doc_ids  = existing["ids"]
                self._metadata = existing["metadatas"]
                self._bm25     = BM25Okapi([c.lower().split() for c in self._corpus])
        except Exception as e:
            _log.warning(f"HybridRetriever: could not load existing docs from ChromaDB: {e}. Starting with empty index.")
            # Non-fatal — start with empty BM25 index; documents will be re-indexed on next ingest

    def index_documents(self, documents: List[Dict[str, Any]]) -> int:
        contents  = [d["content"]          for d in documents]
        metadatas = [d.get("metadata", {}) for d in documents]

        # Generate deterministic IDs from content fingerprint
        # WHY: Prevents re-indexing same content with different API UUIDs
        ids = [
            _generate_content_based_id(content, metadata)
            for content, metadata in zip(contents, metadatas)
        ]

        # Deduplicate within batch (ChromaDB upsert requires unique IDs in batch)
        # WHY: If same content appears twice in input, keep only last occurrence
        seen = {}
        for i, doc_id in enumerate(ids):
            seen[doc_id] = i  # Last index wins

        unique_indices = sorted(seen.values())
        unique_ids = [ids[i] for i in unique_indices]
        unique_contents = [contents[i] for i in unique_indices]
        unique_metadatas = [metadatas[i] for i in unique_indices]

        # dense indexing (ChromaDB)
        embeddings = self._encoder.encode(unique_contents).tolist()

        # CHANGED: Use upsert instead of add
        # WHY: Overwrites existing entries with same ID instead of erroring
        #      Allows safe re-indexing and prevents duplicates
        self._collection.upsert(
            ids=unique_ids,
            embeddings=embeddings,
            documents=unique_contents,
            metadatas=unique_metadatas,
        )

        # Sparse indexing — rebuild BM25 index from ChromaDB truth
        # WHY: After upsert, need to sync BM25 corpus with ChromaDB state
        existing = self._collection.get(include=["documents", "metadatas"])
        self._corpus   = existing["documents"]
        self._doc_ids  = existing["ids"]
        self._metadata = existing["metadatas"]
        self._bm25 = BM25Okapi([text.lower().split() for text in self._corpus])

        return len(unique_ids)  # Return count of unique docs indexed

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
    
    # RRF Fusion
    def _rrf_fusion(
        self,
        dense_results: List[RetrievedDocument],
        sparse_results: List[RetrievedDocument],
        k: int,
    ) -> List[RetrievedDocument]:
        """
        Reciprocal Rank Fusion.

        RRF_score(d) = Σ_r  w_r / (rrf_k + rank_r(d))

        dense_weight  applied to the dense ranking
        sparse_weight applied to the BM25 ranking
        """
        rrf_scores: Dict[str, float] = defaultdict(float)
        doc_map:    Dict[str, RetrievedDocument] = {}

        for rank, doc in enumerate(dense_results):
            rrf_scores[doc.doc_id] += self.dense_weight / (self.rrf_k + rank + 1)
            doc_map[doc.doc_id] = doc

        for rank, doc in enumerate(sparse_results):
            rrf_scores[doc.doc_id] += self.sparse_weight / (self.rrf_k + rank + 1)
            if doc.doc_id not in doc_map:
                doc_map[doc.doc_id] = doc

        sorted_ids = sorted(rrf_scores, key=lambda d: rrf_scores[d], reverse=True)[:k]
        return [
            RetrievedDocument(
                doc_id=did,
                content=doc_map[did].content,
                metadata=doc_map[did].metadata,
                score=rrf_scores[did],
                retrieval_method="hybrid",
            )
            for did in sorted_ids
        ]

    # ------------------------------------------------------------------
    # Hybrid retrieve — main public method 
    # ------------------------------------------------------------------

    def retrieve(
        self,
        query: str,
        k: int = 10,
        filter_metadata: Optional[Dict] = None,
        **kwargs,  
    ) -> List[RetrievedDocument]:
        """
        Hybrid search: dense + sparse → RRF fusion.

        Args:
            query:           Natural-language query string
            k:               Number of final results to return
            filter_metadata: ChromaDB where-clause for dense leg
                             e.g. {"company_id": "jpm", "dimension": "talent"}

        Returns:
            Top-k documents fused by RRF, method="hybrid"
        """
        n = k * 3  # over-fetch before fusion

        dense_results  = self.dense_retrieve(query,  n=n, filter_metadata=filter_metadata)
        sparse_results = self.sparse_retrieve(query, n=n)

        # If sparse filtering is desired, apply it post-retrieval
        # Uses _matches_metadata_filter() to correctly handle $and / $eq syntax
        if filter_metadata:
            sparse_results = [
                r for r in sparse_results
                if _matches_metadata_filter(r.metadata, filter_metadata)
            ]

        return self._rrf_fusion(dense_results, sparse_results, k=k)

    def close(self):
        """Cleanup ChromaDB resources (important on Windows to release file locks)."""
        if hasattr(self, '_collection'):
            self._collection = None
        if hasattr(self, '_chroma'):
            self._chroma = None
        gc.collect()  # Force garbage collection
        time.sleep(0.1)  # Small delay for Windows to release file locks


    # ======================================================================
# HyDE — Hypothetical Document Embeddings  
# ======================================================================

HYDE_PROMPT_TEMPLATE = """You are an expert PE analyst. Write a short hypothetical evidence
passage (2-3 sentences) that would perfectly support a {level_name} ({score:.0f}/100) score
for the {dimension} dimension of an AI-readiness assessment.

The passage should:
- Contain concrete details a real SEC filing or job posting might include
- Use the rubric keywords: {keywords}
- Sound like primary source text, NOT an analyst comment

Write only the passage, no preamble."""


class HyDERetriever:
    """
    Hypothetical Document Embeddings (HyDE) wrapper.

    Instead of embedding the raw analyst query, we ask the LLM to generate
    a *hypothetical* evidence passage and embed that instead.  The hypothesis
    is much closer in embedding-space to real evidence than a short question.

    Usage:
        hyde = HyDERetriever(base_retriever, router)
        results = await hyde.retrieve(
            query="Does NVDA have strong MLOps tooling?",
            dimension="technology_stack",
            score=78, level_name="Good",
            keywords=["mlflow", "sagemaker", "feature store"],
            k=10,
        )
    """

    def __init__(self, base_retriever: HybridRetriever, router: Any):
        """
        Args:
            base_retriever: A HybridRetriever instance (already indexed).
            router:         A ModelRouter instance for LLM calls.
        """
        self.retriever = base_retriever
        self.router = router

    async def retrieve(
        self,
        query: str,
        dimension: str,
        score: float,
        level_name: str,
        keywords: List[str],
        k: int = 10,
        filter_metadata: Optional[Dict] = None,
    ) -> List[RetrievedDocument]:
        """
        HyDE retrieval pipeline:
          1. Generate hypothetical evidence passage via LLM
          2. Blend it with the original query
          3. Run hybrid (dense+sparse) search with the blended query
        """
        # Convert keywords to list if string
        if isinstance(keywords, str):
            keywords = [kw.strip() for kw in keywords.split(",")] if keywords else []
        elif not isinstance(keywords, list):
            keywords = []

        # Step 1: Generate hypothesis
        hypothesis = await self._generate_hypothesis(
            dimension=dimension,
            score=score,
            level_name=level_name,
            keywords=keywords,
        )

        # Step 2: Blend — concatenate so both semantic and keyword signals survive
        blended_query = f"{query} {hypothesis}"

        # Step 3: Standard hybrid search with blended query
        return self.retriever.retrieve(
            query=blended_query,
            k=k,
            filter_metadata=filter_metadata,
        )

    async def _generate_hypothesis(
        self,
        dimension: str,
        score: float,
        level_name: str,
        keywords: List[str],
    ) -> str:
        """Ask the LLM for a hypothetical evidence passage."""
        from app.services.llm.router import TaskType  # local import avoids circular dep

        prompt = HYDE_PROMPT_TEMPLATE.format(
            dimension=dimension.replace("_", " ").title(),
            score=score,
            level_name=level_name,
            keywords=", ".join(keywords[:6]),
        )
        response = await self.router.complete(
            task=TaskType.EVIDENCE_EXTRACTION,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.choices[0].message.content.strip()