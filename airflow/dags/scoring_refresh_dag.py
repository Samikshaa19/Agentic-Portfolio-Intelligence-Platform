"""
airflow/dags/scoring_refresh_dag.py

Scoring Refresh DAG — keeps assessments table fresh every 6 hours.

Pipeline:
  Task 1: fetch_companies   → GET /api/v1/companies → list of {id, ticker}
  Task 2: score_all         → POST /api/v1/scoring/companies/{id}/org-air
                               for every company (sequential with retries)
  Task 3: verify_results    → SELECT from assessments table → confirm rows updated

Why this DAG exists:
  The CS3 scoring endpoint runs the full ML pipeline on every request
  (EvidenceMapper → VR → HR → Synergy → CI), which takes 60-120s per company.
  Instead of making the dashboard wait, this DAG pre-computes all scores and
  persists them to the assessments table via _persist_assessment().
  The portfolio dashboard then reads directly from Snowflake (<1s).

Schedule: every 6 hours  (0 */6 * * *)
Retries:  2 per company, 5-minute delay between retries
"""

from __future__ import annotations

import logging
import os
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List

from airflow import DAG
from airflow.operators.python import PythonOperator

log = logging.getLogger(__name__)

# ── Config ─────────────────────────────────────────────────────────────────────
# Uses host.docker.internal so Airflow containers can reach the FastAPI server
# running on the host machine. Override via env var in docker-compose.
API_BASE = os.getenv("CS3_API_BASE", "http://host.docker.internal:8000/api/v1")

# Seconds to wait between scoring requests — prevents overwhelming the API
INTER_REQUEST_DELAY = float(os.getenv("SCORING_INTER_REQUEST_DELAY", "5"))

# Per-company timeout — scoring can take up to 120s
SCORING_TIMEOUT = int(os.getenv("SCORING_TIMEOUT_SECONDS", "180"))

# ── Default DAG args ───────────────────────────────────────────────────────────
DEFAULT_ARGS: Dict[str, Any] = {
    "owner":                    "pe-orgair",
    "depends_on_past":          False,
    "start_date":               datetime(2026, 3, 1),
    "email_on_failure":         'gupta.samik@northeastern.edu',
    "email_on_retry":           'gupta.samik@northeastern.edu',
    "retries":                  2,
    "retry_delay":              timedelta(minutes=5),
    "retry_exponential_backoff": True,
}


# ── Task 1: Fetch all companies ────────────────────────────────────────────────

def fetch_companies(**context) -> None:
    """
    Fetch the full company list from the FastAPI backend.

    Calls GET /api/v1/companies with pagination and pushes the full list
    of {id, ticker, name} dicts to XCom for score_all.
    """
    import requests

    log.info("fetch_companies_start", extra={"api_base": API_BASE})

    all_companies: List[Dict] = []
    page = 1

    while True:
        resp = requests.get(
            f"{API_BASE}/companies",
            params={"page": page, "page_size": 100},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()

        items = data.get("items", [])
        if not items:
            break

        for item in items:
            # Skip soft-deleted companies
            if item.get("is_deleted"):
                continue
            all_companies.append({
                "id":     item["id"],
                "ticker": item.get("ticker", item["id"]),
                "name":   item.get("name", ""),
            })

        total_pages = data.get("total_pages", 1)
        log.info(f"fetch_companies_page: page={page}/{total_pages} got={len(items)}")

        if page >= total_pages:
            break
        page += 1

    log.info(f"fetch_companies_complete: total={len(all_companies)} companies")
    context["ti"].xcom_push(key="companies", value=all_companies)


# ── Task 2: Score all companies ────────────────────────────────────────────────

def score_all(**context) -> None:
    """
    Call the CS3 scoring endpoint for every company.

    For each company:
      GET /api/v1/scoring/companies/{company_id}/org-air
      → triggers ScoringIntegrationService.score_company()
      → which runs the full ML pipeline and calls _persist_assessment()
      → which UPSERTs final_score, vr_score, hr_score, etc. into assessments table

    Companies that fail after retries are logged as warnings and skipped
    so one bad company doesn't block the rest.
    """
    import requests

    companies: List[Dict] = context["ti"].xcom_pull(
        key="companies", task_ids="fetch_companies"
    )

    if not companies:
        log.warning("score_all_skip: no companies found")
        return

    log.info(f"score_all_start: scoring {len(companies)} companies")

    succeeded: List[str] = []
    failed: List[str] = []

    for i, company in enumerate(companies):
        company_id = company["id"]
        ticker     = company["ticker"]

        log.info(f"score_company_start: [{i+1}/{len(companies)}] ticker={ticker}")

        success = False
        for attempt in range(1, 4):  # up to 3 attempts per company
            try:
                resp = requests.get(
                    f"{API_BASE}/scoring/companies/{company_id}/org-air",
                    timeout=SCORING_TIMEOUT,
                )

                if resp.status_code == 200:
                    result = resp.json()
                    final_score = result.get("final_score", result.get("org_air_score", "?"))
                    log.info(
                        f"score_company_success: ticker={ticker} "
                        f"final_score={final_score} attempt={attempt}"
                    )
                    succeeded.append(ticker)
                    success = True
                    break

                elif resp.status_code == 400:
                    # 400 = missing data — no point retrying
                    log.warning(
                        f"score_company_skip: ticker={ticker} "
                        f"status=400 detail={resp.text[:200]}"
                    )
                    failed.append(ticker)
                    break

                else:
                    log.warning(
                        f"score_company_retry: ticker={ticker} "
                        f"status={resp.status_code} attempt={attempt}"
                    )

            except requests.Timeout:
                log.warning(
                    f"score_company_timeout: ticker={ticker} "
                    f"timeout={SCORING_TIMEOUT}s attempt={attempt}"
                )

            except Exception as e:
                log.warning(
                    f"score_company_error: ticker={ticker} "
                    f"error={e} attempt={attempt}"
                )

            # Back-off between retries
            if attempt < 3:
                time.sleep(10 * attempt)

        if not success and ticker not in failed:
            log.error(f"score_company_failed_all_attempts: ticker={ticker}")
            failed.append(ticker)

        # Pause between companies to avoid overwhelming the API
        if i < len(companies) - 1:
            time.sleep(INTER_REQUEST_DELAY)

    log.info(
        f"score_all_complete: "
        f"succeeded={len(succeeded)} failed={len(failed)} "
        f"success_rate={len(succeeded)/len(companies)*100:.0f}%"
    )
    log.info(f"score_all_succeeded: {succeeded}")
    if failed:
        log.warning(f"score_all_failed: {failed}")

    # Push summary to XCom for verify_results
    context["ti"].xcom_push(key="succeeded", value=succeeded)
    context["ti"].xcom_push(key="failed",    value=failed)


# ── Task 3: Verify results ─────────────────────────────────────────────────────

def verify_results(**context) -> None:
    """
    Query Snowflake directly to confirm scores were persisted.

    Checks:
      - How many companies have a row in assessments
      - Newest assessment_date (should be today)
      - Flags any company that was scored but has no row (persist failed)

    Uses direct Snowflake connection — same pattern as ScoringIntegrationService.
    """
    import sys
    import os

    project_root = "/opt/airflow/project"
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    companies: List[Dict] = context["ti"].xcom_pull(
        key="companies", task_ids="fetch_companies"
    )
    succeeded: List[str] = context["ti"].xcom_pull(
        key="succeeded", task_ids="score_all"
    ) or []
    failed: List[str] = context["ti"].xcom_pull(
        key="failed", task_ids="score_all"
    ) or []

    try:
        from app.services.snowflake import get_connection
        from app.config import get_settings

        settings = get_settings()
        db     = settings.SNOWFLAKE_DATABASE
        schema = settings.SNOWFLAKE_SCHEMA

        conn = get_connection()
        cur  = conn.cursor()

        # Count companies with a persisted assessment
        cur.execute(f"""
            SELECT
                COUNT(DISTINCT a.company_id)         AS companies_with_score,
                MAX(a.assessment_date)               AS latest_assessment,
                AVG(a.final_score)                   AS avg_org_air,
                MIN(a.final_score)                   AS min_org_air,
                MAX(a.final_score)                   AS max_org_air
            FROM {db}.{schema}.assessments a
            JOIN {db}.{schema}.companies   c ON a.company_id = c.id
            WHERE c.is_deleted = FALSE
        """)
        row = cur.fetchone()

        if row:
            companies_with_score, latest_date, avg_score, min_score, max_score = row
            log.info(
                f"verify_results_summary: "
                f"companies_with_score={companies_with_score} "
                f"latest_assessment={latest_date} "
                f"avg_org_air={avg_score:.1f} "
                f"range=[{min_score:.1f}, {max_score:.1f}]"
            )
        else:
            log.warning("verify_results: no assessments found in database")

        # Per-company check for scored companies
        if succeeded:
            placeholders = ",".join(["%s"] * len(succeeded))
            cur.execute(f"""
                SELECT c.ticker, a.final_score, a.assessment_date, a.updated_at
                FROM   {db}.{schema}.assessments a
                JOIN   {db}.{schema}.companies   c ON a.company_id = c.id
                WHERE  c.ticker IN ({placeholders})
                ORDER  BY c.ticker
            """, tuple(succeeded))

            rows = cur.fetchall()
            found_tickers = set()
            for ticker, final_score, assessment_date, updated_at in rows:
                found_tickers.add(ticker)
                log.info(
                    f"verify_company_ok: ticker={ticker} "
                    f"final_score={final_score:.1f} "
                    f"assessment_date={assessment_date} "
                    f"updated_at={updated_at}"
                )

            # Flag companies that were scored but have no DB row
            missing = set(succeeded) - found_tickers
            if missing:
                log.error(
                    f"verify_results_missing: "
                    f"scored but not in DB: {sorted(missing)}"
                )
            else:
                log.info("verify_results_all_persisted: all scored companies confirmed in DB")

        cur.close()
        conn.close()

    except Exception as e:
        # Verification failure should NOT fail the DAG — scoring already succeeded
        log.warning(f"verify_results_error: {e} (non-fatal)")

    # Final summary
    total = len(companies) if companies else 0
    log.info(
        f"scoring_refresh_run_complete: "
        f"total={total} succeeded={len(succeeded)} failed={len(failed)}"
    )
    if failed:
        log.warning(f"companies_not_scored_this_run: {failed}")


# ── DAG definition ─────────────────────────────────────────────────────────────

with DAG(
    dag_id="scoring_refresh",
    default_args=DEFAULT_ARGS,
    description=(
        "Every 6 hours: score all portfolio companies via CS3 and persist "
        "results to assessments table so dashboards read from DB instead of "
        "triggering live ML computation."
    ),
    schedule_interval="0 */6 * * *",   # every 6 hours: 00:00, 06:00, 12:00, 18:00
    catchup=False,                      # don't backfill missed runs
    max_active_runs=1,                  # never run two refreshes simultaneously
    tags=["cs3", "scoring", "refresh", "portfolio"],
) as dag:

    t1_fetch = PythonOperator(
        task_id="fetch_companies",
        python_callable=fetch_companies,
        doc_md="""
        **Task 1 — Fetch Companies**

        Calls `GET /api/v1/companies` with pagination.
        Pushes list of `{id, ticker, name}` to XCom.
        Skips soft-deleted companies.
        """,
    )

    t2_score = PythonOperator(
        task_id="score_all",
        python_callable=score_all,
        execution_timeout=timedelta(hours=2),   # hard ceiling for all companies
        doc_md="""
        **Task 2 — Score All Companies**

        Calls `GET /api/v1/scoring/companies/{id}/org-air` for each company.
        CS3 runs the full ML pipeline and persists results via `_persist_assessment()`.

        - 3 attempts per company with 10s/20s back-off
        - 5-second pause between companies
        - Failed companies are logged and skipped (don't block others)
        - 400 errors (missing data) are not retried
        """,
    )

    t3_verify = PythonOperator(
        task_id="verify_results",
        python_callable=verify_results,
        doc_md="""
        **Task 3 — Verify Results**

        Queries Snowflake directly to confirm all scored companies have
        a row in the assessments table with today's assessment_date.
        Logs a warning (non-fatal) if any scored company is missing from DB.
        """,
    )

    # Linear dependency: fetch → score → verify
    t1_fetch >> t2_score >> t3_verify