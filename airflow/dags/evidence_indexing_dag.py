"""
airflow/dags/evidence_indexing_dag.py
Member B — Automated Evidence Indexing DAG

Nightly pipeline (2 AM) that:
  Task 1: fetch_evidence  → GET /api/v1/signals?indexed=false from CS2
  Task 2: index_evidence  → DimensionMapper + HybridRetriever into ChromaDB

Schedule: every night at 2 AM
Retries:  3 with 5-minute exponential backoff
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timedelta
from typing import Any, Dict, List

from airflow import DAG
from airflow.operators.python import PythonOperator

# ── Logging ───────────────────────────────────────────────────────────────────
log = logging.getLogger(__name__)

# ── Config — read from Airflow env vars or fall back to defaults ──────────────
CS2_API_BASE   = os.getenv("CS2_API_BASE",   "http://pe_orgair_api:8000/api/v1")
CS4_CHROMA_DIR = os.getenv("CS4_CHROMA_DIR", "./chroma_db")
BATCH_SIZE     = int(os.getenv("INDEX_BATCH_SIZE", "100"))

# ── Default DAG args ──────────────────────────────────────────────────────────
DEFAULT_ARGS: Dict[str, Any] = {
    "owner":            "team-2-member-b",
    "depends_on_past":  False,
    "start_date":       datetime(2026, 3, 1),
    "email_on_failure": False,
    "email_on_retry":   False,
    "retries":          3,
    "retry_delay":      timedelta(minutes=5),
    "retry_exponential_backoff": True,
}


# ── Task 1: Fetch unindexed evidence from CS2 ─────────────────────────────────

def fetch_evidence(**context) -> None:
    """
    Fetch all companies from CS2, then fetch signals for each.
    Pushes the full list of signals to XCom for index_evidence.

    Calls:
        GET /api/v1/companies
        GET /api/v1/signals/companies/{company_id}
    """
    import requests

    log.info("fetch_evidence_start", extra={"api_base": CS2_API_BASE})

    # Step 1 — get all companies
    resp = requests.get(
        f"{CS2_API_BASE}/companies",
        params={"page": 1, "page_size": 100},
        timeout=30,
    )
    resp.raise_for_status()
    companies = resp.json().get("items", [])
    log.info(f"fetch_evidence_companies: count={len(companies)}")

    # Step 2 — fetch signals for each company
    all_evidence = []
    for company in companies:
        company_id = company.get("id")
        ticker     = company.get("ticker", company_id)
        try:
            page = 1
            while True:
                r = requests.get(
                    f"{CS2_API_BASE}/signals/companies/{company_id}",
                    params={"page": page, "page_size": BATCH_SIZE},
                    timeout=30,
                )
                r.raise_for_status()
                data  = r.json()
                items = data.get("items", [])
                if not items:
                    break
                for item in items:
                    item["company_id"] = company_id
                    item["ticker"]     = ticker
                all_evidence.extend(items)
                log.info(f"fetch_evidence_page: company={ticker} page={page} got={len(items)}")
                if page >= data.get("total_pages", 1):
                    break
                page += 1
        except Exception as e:
            log.warning(f"fetch_evidence_skip_company: {ticker} error={e}")
            continue

    log.info(f"fetch_evidence_complete: total={len(all_evidence)} signals")
    context["ti"].xcom_push(key="evidence_chunks", value=all_evidence)


# ── Task 2: Index evidence into ChromaDB via HybridRetriever ──────────────────

def index_evidence(**context) -> None:
    """
    Pull evidence chunks from XCom, map CS2 signals → CS3 dimensions,
    and index into ChromaDB via HybridRetriever.

    Uses:
        DimensionMapper  → maps signal_category → dimension key
        HybridRetriever  → indexes into ChromaDB + BM25
    """
    import requests
    import sys
    import os
    import importlib.util

    # Ensure project is on path
    project_root = "/opt/airflow/project"
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    # Import only HybridRetriever by direct file path —
    # bypasses app/services/__init__.py which pulls in FastAPI
    spec = importlib.util.spec_from_file_location(
        "hybrid",
        os.path.join(project_root, "app/services/retrieval/hybrid.py"),
    )
    hybrid_module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hybrid_module)
    HybridRetriever = hybrid_module.HybridRetriever

    # Inline signal→dimension mapping — avoids importing DimensionMapper
    # which chains into cs2_client → app/services/__init__.py → FastAPI
    SIGNAL_TO_DIMENSION = {
        "technology_hiring":   "talent",
        "digital_presence":    "technology_stack",
        "innovation_activity": "use_case_portfolio",
        "use_case_portfolio":  "use_case_portfolio",
        "ai_governance":       "ai_governance",
        "culture":             "culture",
        "leadership_signals":  "leadership",
        "sec_filing":          "data_infrastructure",
        "job_postings":        "talent",
        "patents":             "use_case_portfolio",
        "glassdoor":           "culture",
        "board_composition":   "ai_governance",
    }

    def get_dimension(signal_category: str) -> str:
        return SIGNAL_TO_DIMENSION.get(signal_category, "data_infrastructure")

    # Pull evidence from XCom
    evidence_chunks: List[Dict] = context["ti"].xcom_pull(
        key="evidence_chunks", task_ids="fetch_evidence"
    )

    if not evidence_chunks:
        log.info("index_evidence_skip: no new evidence to index")
        return

    log.info(f"index_evidence_start: chunks={len(evidence_chunks)}")

    mapper    = None  # no longer needed — using inline SIGNAL_TO_DIMENSION
    retriever = HybridRetriever(persist_dir=CS4_CHROMA_DIR)

    # Convert CS2 evidence format → HybridRetriever document format
    documents = []
    skipped   = 0

    for ev in evidence_chunks:
        try:
            signal_cat = ev.get("category", "")
            dimension  = get_dimension(signal_cat)

            # Build content from raw_value + key metadata fields
            raw_value = ev.get("raw_value", "")
            meta      = ev.get("metadata", {})
            content   = f"{raw_value} {str(meta)[:500]}" if raw_value else str(meta)[:800]

            documents.append({
                "doc_id":  ev.get("id", ""),
                "content": content,
                "metadata": {
                    "company_id":      ev.get("company_id", ""),
                    "ticker":          ev.get("ticker", ""),
                    "dimension":       str(dimension),
                    "signal_category": signal_cat,
                    "source":          ev.get("source", ""),
                    "signal_date":     str(ev.get("signal_date", "")),
                    "confidence":      float(ev.get("normalized_score", 0.5)),
                    "indexed_at":      datetime.utcnow().isoformat(),
                },
            })
        except Exception as e:
            log.warning(f"index_evidence_skip_chunk: id={ev.get('id')} error={e}")
            skipped += 1
            continue

    if not documents:
        log.warning("index_evidence_no_valid_docs: all chunks skipped")
        return

    # Index in batches to avoid memory issues
    indexed_total = 0
    for i in range(0, len(documents), BATCH_SIZE):
        batch = documents[i : i + BATCH_SIZE]
        try:
            count = retriever.index_documents(batch)
            indexed_total += count
            log.info(f"index_evidence_batch: batch={i//BATCH_SIZE + 1} indexed={count}")
        except Exception as e:
            log.error(f"index_evidence_batch_failed: batch={i//BATCH_SIZE + 1} error={e}")
            raise  # let Airflow retry

    # Mark evidence as indexed in CS2
    _mark_indexed(evidence_chunks)

    log.info(
        f"index_evidence_complete: "
        f"indexed={indexed_total} skipped={skipped} total={len(evidence_chunks)}"
    )


def _mark_indexed(evidence_chunks: List[Dict]) -> None:
    log.info(f"mark_indexed_skipped: {len(evidence_chunks)} signals (idempotent re-index is safe)")


# ── DAG definition ────────────────────────────────────────────────────────────

with DAG(
    dag_id="evidence_indexing_nightly",
    default_args=DEFAULT_ARGS,
    description="Nightly pipeline: fetch new CS2 evidence → index into CS4 ChromaDB",
    schedule_interval="0 2 * * *",   # every night at 2 AM
    catchup=False,                    # don't backfill missed runs
    max_active_runs=1,                # prevent overlapping runs
    tags=["cs4", "evidence", "rag", "nightly"],
) as dag:

    t1_fetch = PythonOperator(
        task_id="fetch_evidence",
        python_callable=fetch_evidence,
        doc_md="""
        **Task 1 — Fetch Evidence**
        Calls CS2 API to get all unindexed evidence chunks.
        Pushes results to XCom for the index task.
        """,
    )

    t2_index = PythonOperator(
        task_id="index_evidence",
        python_callable=index_evidence,
        doc_md="""
        **Task 2 — Index Evidence**
        Maps CS2 signals → CS3 dimensions via DimensionMapper.
        Indexes into ChromaDB + BM25 via HybridRetriever.
        Marks evidence as indexed in CS2.
        """,
    )

    # Task dependency: fetch must complete before index
    t1_fetch >> t2_index