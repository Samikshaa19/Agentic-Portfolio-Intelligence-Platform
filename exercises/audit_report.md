# CS4 End-to-End Pipeline Audit Report
**Date:** 2026-03-11
**Target:** NVDA (NVIDIA Corporation) — Dimension: DATA_INFRASTRUCTURE
**Pipeline Entry Point:** `exercises/complete_pipeline.py`

---

## Pipeline Status

| # | Stage | System | Status | Notes |
|---|-------|--------|--------|-------|
| 1 | Company Lookup | CS1 `/api/v1/companies` | ✅ PASS | Returns NVDA metadata via paginated scan |
| 1b | Industry Lookup | CS1 `/api/v1/industries` | ❌ SKIP | Returns HTTP 500 — Redis (`pe_orgair_redis:6379`) unavailable outside Docker; mitigated with `FALLBACK_SECTOR_WEIGHTS` |
| 2 | Dimension Scores + Rubric | CS3 `/api/v1/scoring/companies/{id}/org-air` | ✅ PASS | Full 7-dimension breakdown; rubric from local constants |
| 3 | Evidence Fetch | CS2 `/api/v1/signals/companies/{id}` | ✅ PASS | 16 raw → 10 unique (6 duplicates removed) |
| 4 | ChromaDB Index Verify | Local `./chroma_data/chroma.sqlite3` | ✅ PASS | 156 docs for NVDA; collection `pe_evidence` healthy |
| 5 | Hybrid Retrieval | HybridRetriever (Dense + BM25 + RRF) | ✅ PASS | 10 results; BM25 sparse filter fixed via `_matches_filter()` |
| 6 | Justification Generation | LLM (claude-sonnet-4-20250514) | ✅ PASS | 5 cited, 5 gaps, evidence_strength=moderate, 1444-char summary |
| — | JPM Pipeline | All stages | ❌ BLOCKED | ChromaDB has 0 JPM docs; JPM commented out in `scripts/index_cs2_evidence.py` |

---

## Real Value Trace — NVDA DATA_INFRASTRUCTURE

### Stage 1 — CS1: Company Lookup

| Field | Value | Origin |
|-------|-------|--------|
| `company_id` | `cc9e0401-3f70-4eaa-bf4f-42786881c777` | CS1 `/api/v1/companies` — `items[].id` |
| `name` | NVIDIA Corporation | CS1 `/api/v1/companies` — `items[].name` |
| `ticker` | NVDA | Query param / matched from list |
| `industry_id` | (from CS1 companies table) | CS1 `/api/v1/companies` — `items[].industry_id` |
| `sector` | `technology` | Hardcoded fallback (`KNOWN_SECTORS`) — CS1 `/industries` 500s |
| `position_factor` | 0.0+ | CS1 `/api/v1/companies` — `items[].position_factor` |
| `market_cap_percentile` | `0.99` | `DEFAULT_MARKET_CAP_PERCENTILES["technology"]` in `cs1_company_service.py` |
| `dimension_weights` | `{data_infrastructure: 0.15, ai_governance: 0.15, ...}` | `FALLBACK_SECTOR_WEIGHTS["technology"]` in `cs1_company_service.py` |

**Endpoint used:** `GET /api/v1/companies?page=1&page_size=100` — scanned items list by ticker match

---

### Stage 2 — CS3: Dimension Scores + Rubric

| Field | Value | Origin |
|-------|-------|--------|
| `org_air_score` | 63.5572 | CS3 `GET /api/v1/scoring/companies/{id}/org-air` — `.org_air_score` |
| `vr_score` | 55.0491 | CS3 org-air response — `.vr_score` |
| `hr_score` | 86.8712 | CS3 org-air response — `.hr_score` |
| `confidence_interval` | [58.xx, 69.xx] | CS3 org-air response — `.confidence_interval` |
| `data_infrastructure.score` | **55.92** | CS3 `dimension_scores["data_infrastructure"].score` |
| `data_infrastructure.level` | **L3 (Adequate)** | `ScoreLevel.from_score(55.92)` — `enums.py:ScoreLevel` |
| `data_infrastructure.CI` | [52.01, 59.83] | CS3 `dimension_scores["data_infrastructure"].confidence_interval` |
| `rubric_source` | LOCAL constants | `app/services/shared/constants.py` — `RUBRIC_KEYWORDS["data_infrastructure"][3]` |
| `rubric_keywords (L3)` | migration, hybrid, modernizing, cloud adoption, roadmap, ... (18 kw) | `RUBRIC_KEYWORDS` dict in `constants.py` — no HTTP call |

---

### Stage 3 — CS2: Evidence Fetch + DimensionMapper

| Field | Value | Origin |
|-------|-------|--------|
| `raw_signals` | 16 | CS2 `GET /api/v1/signals/companies/{id}` — full list |
| `unique_signals` | **10** (6 duplicates removed) | CS2Client deduplication in `cs2_client.py` |
| `source_types` | leadership_signals×2, glassdoor×1, sec_10k_item_7×1, sec_10k_item_1a×1, sec_10k_item_1×1, board_proxy×1, patent×1, digital_presence×1, job_posting×1 | CS2 evidence `.source_type` field |
| `signal_categories` | (various) | CS2 evidence `.signal_category` field |
| `confidence range` | min=0.65, max=0.95 (approx) | CS2 evidence `.confidence` field |
| `dimension_weights (sum)` | 1.00 for each category | `app/services/retrieval/dimension_mapper.py` — `get_dimension_weights()` |
| `primary_dim mapping` | e.g. `leadership_change` → `ai_governance` | `dimension_mapper.py` — `get_primary_dimension()` |

---

### Stage 4 — ChromaDB Index Verification

| Field | Value | Origin |
|-------|-------|--------|
| `persist_dir` | `./chroma_data` | `HybridRetriever.__init__` default |
| `collection_name` | `pe_evidence` | `HybridRetriever._chroma.get_or_create_collection()` |
| `hnsw:space` | `cosine` | Collection metadata at creation time |
| `encoder` | `all-MiniLM-L6-v2` | `SentenceTransformer("all-MiniLM-L6-v2")` in `hybrid.py` |
| `embedding_dim` | 384 | all-MiniLM-L6-v2 output dimension |
| `total_docs` | **156** | `collection.count()` |
| `BM25_corpus_size` | **156** | `len(retriever._corpus)` — rehydrated from ChromaDB at init |
| `SQLite_file` | `./chroma_data/chroma.sqlite3` | ChromaDB PersistentClient write path |
| `docs_for_DATA_INFRA` | 3+ (sample shown) | `collection.get(where={"$and": [{company_id}, {dimension}]})` |

---

### Stage 5 — Hybrid Retrieval (Dense + BM25 + RRF)

| Field | Value | Origin |
|-------|-------|--------|
| `query` | `"migration hybrid modernizing cloud adoption roadmap"` | `rubric_keywords[:5]` joined — from Stage 2 |
| `filter_metadata` | `{"$and": [{"company_id": {"$eq": "cc9e0401..."}}, {"dimension": {"$eq": "data_infrastructure"}}]}` | Stage 1 company_id + Stage 2 dimension |
| `dense_weight` | 0.6 | `HybridRetriever.__init__` default |
| `sparse_weight` | 0.4 | `HybridRetriever.__init__` default |
| `rrf_k` | 60 | `HybridRetriever.__init__` default |
| `over_fetch_n` | 30 (k×3) | `retrieve()` internal — `n = k * 3` |
| `dense_results` | 10 docs | ChromaDB `collection.query(where=filter_metadata)` |
| `BM25_raw` | 30 docs (full corpus) | `BM25Okapi.get_scores()` unfiltered |
| `BM25_after_filter` | **6 docs** | `_matches_filter()` post-filter — BM25 fix confirmed working |
| `final_results` | **10 docs** | RRF fusion: `score = weight / (rrf_k + rank + 1)` |
| `retrieval_method` | `"hybrid"` | Set in `_rrf_fusion()` return |

**RRF formula:** `rrf_score(d) = 0.6/(60+rank_dense+1) + 0.4/(60+rank_sparse+1)`

---

### Stage 6 — Justification Generation

| Field | Value | Origin |
|-------|-------|--------|
| `retrieved_docs` | 15 (top_k default) | `generate_justification(top_k=15)` |
| `cited_evidence` | **5 items** | `_match_to_rubric()` in `generation/generator.py` |
| `gaps` | **5 items** | `_identify_gaps()` in `justification/gap_analysis.py` |
| `evidence_strength` | `"moderate"` | `_assess_strength()` in `justification/gap_analysis.py` |
| `LLM_model` | `claude-sonnet-4-20250514` | `ModelRouter` — `TaskType.JUSTIFICATION_GENERATION` |
| `summary_length` | 1444 chars | LLM response `.choices[0].message.content` |
| `prompt_template` | `JUSTIFICATION_PROMPT` in `llm_orchestration.py` | Company, dimension, score, rubric, evidence, gaps |
| `sanitize_input` | Applied to company_id, dimension, rubric_criteria | `sanitize_input()` — prompt injection + PII detection |

---

## Real Value Trace — JPM DATA_INFRASTRUCTURE

**Status: BLOCKED — 0 documents in ChromaDB for JPM**

| Check | Result |
|-------|--------|
| CS1 JPM company record | EXISTS — `company_id: 0c5c7684-48a4-4e3c-8e24-98c96a18f2f0` |
| CS3 JPM assessment | EXISTS — org-air API available |
| ChromaDB JPM docs | **0 documents** |
| Root cause | `scripts/index_cs2_evidence.py` has JPM commented out |

**Fix to unblock JPM:**
1. Edit `scripts/index_cs2_evidence.py` — uncomment JPM:
   ```python
   TARGET_COMPANIES = {
       "JPM": "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0",   # uncomment this
       "NVDA": "cc9e0401-3f70-4eaa-bf4f-42786881c777"
   }
   ```
2. Run: `poetry run python scripts/index_cs2_evidence.py` (requires CS2 API + ChromaDB running)
3. Stages 1-3 and 6 would work immediately for JPM; Stages 4-5 need the indexing step above

---

## Data Flow Diagram

```
  INPUT: ticker="NVDA"
         dimension=DATA_INFRASTRUCTURE
         base_url=http://localhost:8000
         chroma_dir=./chroma_data
         |
         v
+---------------------------+
|  STAGE 1: CS1             |     GET /api/v1/companies?page=1&page_size=100
|  Company Lookup           | --> scan by ticker
|                           |
|  OUT: company_id          |     "cc9e0401-3f70-4eaa-bf4f-42786881c777"
|       sector              |     "technology"  (KNOWN_SECTORS fallback)
|       dimension_weights   |     FALLBACK_SECTOR_WEIGHTS["technology"]
|       market_cap_pct      |     0.99
+---------------------------+
         |
         v
+---------------------------+
|  STAGE 2: CS3             |     GET /api/v1/scoring/companies/{id}/org-air
|  Dimension Scores         | --> full 7-dim breakdown
|                           |
|  OUT: org_air_score       |     63.5572
|       data_infra.score    |     55.92
|       data_infra.level    |     L3  (Adequate)  <-- ScoreLevel.from_score()
|       rubric_keywords     |     ['migration','hybrid','modernizing',...]
|       rubric_source       |     LOCAL: app/services/shared/constants.py
+---------------------------+
         |
         v
+---------------------------+
|  STAGE 3: CS2             |     GET /api/v1/signals/companies/{id}
|  Evidence Fetch           | --> 16 raw, 10 unique (6 dupes removed)
|                           |
|  OUT: evidence_list[]     |     10 EvidenceItem objects
|       source_type dist.   |     sec_10k, job_posting, glassdoor, patent...
|       category weights    |     dimension_mapper.py (sum=1.00 each)
+---------------------------+
         |
         v
+---------------------------+
|  STAGE 4: ChromaDB        |     ./chroma_data/chroma.sqlite3
|  Index Verification       | --> PersistentClient get_or_create_collection
|                           |
|  collection: pe_evidence  |     hnsw:space=cosine
|  encoder: all-MiniLM-L6   |     384-dim embeddings
|  total_docs               |     156 (NVDA only; JPM=0)
|  BM25_corpus              |     156 (rehydrated from ChromaDB at init)
+---------------------------+
         |
         v
+---------------------------+
|  STAGE 5: Hybrid Retrieve |
|  Dense + BM25 + RRF       |
|                           |
|  query: "migration hybrid  |     rubric_keywords[:5] joined
|          modernizing ..."  |
|  filter: company_id=NVDA  |     $and: [company_id, dimension]
|          dimension=data_i  |
|                           |
|  dense (ChromaDB):        |     n=30, cosine similarity
|    score = 1 - distance   |     384-dim embedding query
|                           |
|  sparse (BM25):           |     n=30, BM25Okapi.get_scores()
|    post-filter via        |     _matches_filter() -- handles $and/$eq
|    _matches_filter()      |     6 docs pass filter
|                           |
|  RRF fusion:              |     score = w/(rrf_k+rank+1)
|    dense_weight=0.6       |     dense_w=0.6, sparse_w=0.4, k=60
|    sparse_weight=0.4      |
|                           |
|  OUT: 10 RetrievedDoc     |     method="hybrid", rrf_score ranked
+---------------------------+
         |
         v
+---------------------------+
|  STAGE 6: Justification   |
|  Generation               |
|                           |
|  _match_to_rubric()       |     cited_evidence = 5 items
|  _identify_gaps()         |     gaps = 5 items
|  _assess_strength()       |     evidence_strength = "moderate"
|                           |
|  sanitize_input()         |     prompt injection + PII check
|  LLM: ModelRouter         |     TaskType.JUSTIFICATION_GENERATION
|    primary: claude-sonnet |     claude-sonnet-4-20250514
|    fallback: gpt-4o       |     (if Anthropic unavailable)
|                           |
|  OUT: ScoreJustification  |     summary=1444 chars
|       .cited_evidence     |     5 CitedEvidence
|       .gaps               |     5 gap strings
|       .evidence_strength  |     "moderate"
|       .summary            |     IC-ready 150-200 word paragraph
+---------------------------+
         |
         v
  OUTPUT: ScoreJustification
          (used by IC prep workflow / API response)
```

---

## Bugs Fixed

| # | File | Bug | Fix |
|---|------|-----|-----|
| 1 | `app/services/justification/generate_justification.py` | `filter_metadata` used flat dict `{"company_id": id}` — ChromaDB ignores dimension filter in multi-field queries | Changed to `{"$and": [{"company_id": {"$eq": id}}, {"dimension": {"$eq": dim}}]}` |
| 2 | `app/services/workflows/ic_orchestrator.py:130` | `dim_score.level.name` returns Python enum name `"LEVEL_3"` instead of label | Changed to `dim_score.level.name_label` which returns `"Adequate"` |
| 3 | `app/services/justification/llm_orchestration.py:13` | `from streamlit import text` — dead import; crashes server if streamlit not installed | Removed the import entirely |
| 4 | `app/models/scoring.py` | Duplicate `class ScoreLevel(Enum)` with tuple values — shadowed the int-based `ScoreLevel` from `enums.py`; `RubricCriteria.level` typed as wrong `ScoreLevel` | Removed the duplicate class and redundant imports |
| 5 | `app/services/retrieval/hybrid.py` | BM25 sparse post-filter used `filter_metadata.items()` which iterates `("$and", [...])` — `metadata.get("$and")` is always None → ALL sparse results silently dropped | Added `_matches_filter()` helper that properly handles `$and`/`$or`/`$eq`/`$ne` |
| 6 | `app/routers/search.py`, `justify.py`, `ic_prep.py` | Module-level `HybridRetriever()` instantiation at import time — loads SentenceTransformer + ChromaDB, causing server startup hang | Converted to `@lru_cache(maxsize=1)` getter functions for lazy initialization |

---

## Value Origin Map — Full Table

| Pipeline Value | Raw Value (NVDA) | Origin File | Origin Field/Method |
|----------------|-----------------|-------------|---------------------|
| company_id | `cc9e0401-3f70-4eaa-bf4f-42786881c777` | CS1 API `/companies` | `items[].id` |
| sector | `technology` | `cs1_company_service.py` | `KNOWN_SECTORS` dict (fallback) |
| market_cap_percentile | `0.99` | `cs1_company_service.py` | `DEFAULT_MARKET_CAP_PERCENTILES["technology"]` |
| dimension_weights | `{data_infrastructure: 0.15, ...}` | `cs1_company_service.py` | `FALLBACK_SECTOR_WEIGHTS["technology"]` |
| org_air_score | `63.5572` | CS3 API `/scoring/.../org-air` | `.org_air_score` |
| vr_score | `55.0491` | CS3 API `/scoring/.../org-air` | `.vr_score` |
| hr_score | `86.8712` | CS3 API `/scoring/.../org-air` | `.hr_score` |
| data_infra score | `55.92` | CS3 API `/scoring/.../org-air` | `dimension_scores["data_infrastructure"].score` |
| data_infra level | `L3 (Adequate)` | `app/models/enums.py` | `ScoreLevel.from_score(55.92)` |
| data_infra CI | `[52.01, 59.83]` | CS3 API `/scoring/.../org-air` | `dimension_scores["data_infrastructure"].confidence_interval` |
| rubric keywords | `['migration', 'hybrid', ...]` | `app/services/shared/constants.py` | `RUBRIC_KEYWORDS["data_infrastructure"][3]` |
| evidence count (raw) | `16` | CS2 API `/signals/companies/{id}` | Response list length |
| evidence count (unique) | `10` | `cs2_client.py` | Deduplication logic |
| ChromaDB total docs | `156` | `./chroma_data/chroma.sqlite3` | `collection.count()` |
| BM25 corpus | `156 docs` | `hybrid.py` | `_corpus` list rehydrated at `__init__` |
| BM25 filtered docs | `6` | `hybrid.py` | `_matches_filter()` post-filter |
| hybrid results | `10 docs` | `hybrid.py` | `_rrf_fusion()` top-k |
| cited_evidence | `5 items` | `generation/generator.py` | `_match_to_rubric()` |
| gaps | `5 items` | `justification/gap_analysis.py` | `_identify_gaps()` |
| evidence_strength | `"moderate"` | `justification/gap_analysis.py` | `_assess_strength()` |
| LLM model | `claude-sonnet-4-20250514` | `app/services/llm/router.py` | `ModelRouter.complete(TaskType.JUSTIFICATION_GENERATION)` |
| summary length | `1444 chars` | `llm_orchestration.py` | `response.choices[0].message.content` |

---

## Environment Notes

- **Redis unavailable:** CS1 `/api/v1/industries` returns HTTP 500 when run outside Docker. The endpoint requires `pe_orgair_redis:6379` which is a Docker-internal hostname. Mitigation: `FALLBACK_SECTOR_WEIGHTS` and `KNOWN_SECTORS` in `cs1_company_service.py`.
- **ChromaDB JPM absent:** `scripts/index_cs2_evidence.py` has JPM commented out in `TARGET_COMPANIES`. The CS2 API, CS3 API, and CS1 lookup all work for JPM — only ChromaDB indexing is missing.
- **Pipeline file:** `exercises/complete_pipeline.py` — run with `poetry run python exercises/complete_pipeline.py`
- **Server startup:** `poetry run uvicorn app.main:app --reload` — startup hang is fixed via lazy `@lru_cache` retriever init.
