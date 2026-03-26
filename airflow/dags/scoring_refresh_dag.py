"""
airflow/dags/scoring_refresh_dag.py

Scoring Refresh DAG — keeps assessments table fresh every 6 hours.

Pipeline:
  Task 1: fetch_companies   → Direct Snowflake query (no HTTP — avoids timeout)
  Task 2: score_all         → GET /api/v1/scoring/companies/{id}/org-air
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
API_BASE = os.getenv("CS3_API_BASE", "http://host.docker.internal:8000/api/v1")
INTER_REQUEST_DELAY = float(os.getenv("SCORING_INTER_REQUEST_DELAY", "5"))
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

def _load_snowflake_modules():
    """
    Load get_connection and get_settings directly by file path.

    app/services/__init__.py imports assessments_service which imports
    fastapi — not installed in the Airflow container. Loading by file path
    bypasses __init__.py entirely (same pattern as evidence_indexing_dag.py).
    """
    import importlib.util, sys

    project_root = "/opt/airflow/project"
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    def _load(module_name, rel_path):
        if module_name in sys.modules:
            return sys.modules[module_name]
        spec = importlib.util.spec_from_file_location(
            module_name, f"{project_root}/{rel_path}"
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = mod
        spec.loader.exec_module(mod)
        return mod

    snowflake_mod = _load("app.services.snowflake", "app/services/snowflake.py")
    config_mod    = _load("app.config",             "app/config.py")
    return snowflake_mod.get_connection, config_mod.get_settings


def fetch_companies(**context) -> None:
    """
    Fetch the full company list directly from Snowflake.

    Previously called GET /api/v1/companies which timed out because
    host.docker.internal:8000 was unreachable from the Airflow container.
    Direct Snowflake query avoids the HTTP dependency entirely.
    """
    get_connection, get_settings = _load_snowflake_modules()

    settings = get_settings()
    db     = settings.SNOWFLAKE_DATABASE
    schema = settings.SNOWFLAKE_SCHEMA

    log.info("fetch_companies_start")

    conn = get_connection()
    cur  = conn.cursor()
    try:
        cur.execute(f"""
            SELECT id, ticker, name
            FROM {db}.{schema}.companies
            WHERE is_deleted = FALSE
              AND ticker IS NOT NULL
            ORDER BY ticker
        """)
        rows = cur.fetchall()
    finally:
        cur.close()
        conn.close()

    all_companies = [
        {"id": row[0], "ticker": row[1], "name": row[2]}
        for row in rows
    ]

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

            if attempt < 3:
                time.sleep(10 * attempt)

        if not success and ticker not in failed:
            log.error(f"score_company_failed_all_attempts: ticker={ticker}")
            failed.append(ticker)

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

    context["ti"].xcom_push(key="succeeded", value=succeeded)
    context["ti"].xcom_push(key="failed",    value=failed)


# ── Task 3: Populate assessment_history ──────────────────────────────────────────────

def populate_history(**context) -> None:
    """
    Write one row per company into assessment_history after scoring completes.

    Why here instead of integration_service Step 14:
      Step 14 calls asyncio.run() inside FastAPI's running event loop ->
      RuntimeError silently swallowed -> history never written.
      Running it here in a plain Airflow task (no event loop) works reliably.

    Reads freshly scored data from the assessments table and inserts into
    assessment_history. Uses INSERT (not UPSERT) so every DAG run adds a
    new historical data point -- enabling trend charts in the dashboard.
    """
    import json
    import uuid
    from datetime import datetime, timezone

    get_connection, get_settings = _load_snowflake_modules()

    succeeded: List[str] = context["ti"].xcom_pull(
        key="succeeded", task_ids="score_all"
    ) or []

    if not succeeded:
        log.warning("populate_history_skip: no succeeded companies")
        return

    settings = get_settings()
    db     = settings.SNOWFLAKE_DATABASE
    schema = settings.SNOWFLAKE_SCHEMA

    conn = get_connection()
    cur  = conn.cursor()

    try:
        placeholders = ",".join(["%s"] * len(succeeded))
        cur.execute(f"""
            SELECT
                c.id          AS company_id,
                c.name        AS company_name,
                a.final_score,
                a.calculation_details,
                a.assessment_date
            FROM {db}.{schema}.assessments a
            JOIN {db}.{schema}.companies   c ON a.company_id = c.id
            WHERE c.ticker IN ({placeholders})
              AND c.is_deleted = FALSE
            ORDER BY c.ticker
        """, tuple(succeeded))

        rows = cur.fetchall()
        log.info(f"populate_history_fetched: {len(rows)} companies to write")

        inserted = 0
        for company_id, company_name, final_score, calc_details_raw, assessment_date in rows:
            dimension_scores = {}
            if calc_details_raw:
                try:
                    details = (
                        calc_details_raw
                        if isinstance(calc_details_raw, dict)
                        else json.loads(calc_details_raw)
                    )
                    dimension_scores = details.get("dimension_scores", {})
                except Exception:
                    pass

            assessment_id = str(uuid.uuid4())
            cur.execute(f"""
                INSERT INTO {db}.{schema}.assessment_history (
                    assessment_id, company_id, company_name, fund_id,
                    overall_score, dimension_scores, assessment_date, notes
                )
                SELECT %s, %s, %s, %s, %s, PARSE_JSON(%s), %s, %s
            """, (
                assessment_id,
                str(company_id),
                str(company_name),
                "default",
                float(final_score),
                json.dumps(dimension_scores),
                assessment_date,
                f"Scored by scoring_refresh DAG run {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}",
            ))
            inserted += 1
            log.info(f"populate_history_inserted: company={company_name} score={float(final_score):.1f}")

        conn.commit()
        log.info(f"populate_history_complete: inserted={inserted} rows into assessment_history")

    except Exception as e:
        conn.rollback()
        log.error(f"populate_history_failed: {e}")
        raise
    finally:
        cur.close()
        conn.close()


# ── Task 4: Verify results ─────────────────────────────────────────────────────

def verify_results(**context) -> None:
    """
    Query Snowflake directly to confirm scores were persisted.
    """
    get_connection, get_settings = _load_snowflake_modules()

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

        settings = get_settings()
        db     = settings.SNOWFLAKE_DATABASE
        schema = settings.SNOWFLAKE_SCHEMA

        conn = get_connection()
        cur  = conn.cursor()

        cur.execute(f"""
            SELECT
                COUNT(DISTINCT a.company_id)  AS companies_with_score,
                MAX(a.assessment_date)        AS latest_assessment,
                AVG(a.final_score)            AS avg_org_air,
                MIN(a.final_score)            AS min_org_air,
                MAX(a.final_score)            AS max_org_air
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

        if succeeded:
            placeholders = ",".join(["%s"] * len(succeeded))
            cur.execute(f"""
                SELECT c.ticker, a.final_score, a.assessment_date
                FROM   {db}.{schema}.assessments a
                JOIN   {db}.{schema}.companies   c ON a.company_id = c.id
                WHERE  c.ticker IN ({placeholders})
                ORDER  BY c.ticker
            """, tuple(succeeded))

            rows = cur.fetchall()
            found_tickers = set()
            for ticker, final_score, assessment_date in rows:
                found_tickers.add(ticker)
                log.info(
                    f"verify_company_ok: ticker={ticker} "
                    f"final_score={final_score:.1f} "
                    f"assessment_date={assessment_date}"
                )

            missing = set(succeeded) - found_tickers
            if missing:
                log.error(f"verify_results_missing: scored but not in DB: {sorted(missing)}")
            else:
                log.info("verify_results_all_persisted: all scored companies confirmed in DB")

        cur.close()
        conn.close()

    except Exception as e:
        log.warning(f"verify_results_error: {e} (non-fatal)")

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
    schedule_interval="0 */6 * * *",
    catchup=False,
    max_active_runs=1,
    tags=["cs3", "scoring", "refresh", "portfolio"],
) as dag:

    t1_fetch = PythonOperator(
        task_id="fetch_companies",
        python_callable=fetch_companies,
    )

    t2_score = PythonOperator(
        task_id="score_all",
        python_callable=score_all,
        execution_timeout=timedelta(hours=2),
    )

    t3_history = PythonOperator(
        task_id="populate_history",
        python_callable=populate_history,
        doc_md="""
        **Task 3 - Populate assessment_history**
        Reads freshly scored data from assessments table and inserts into
        assessment_history. One row per company per DAG run.
        Bypasses FastAPI event loop -- fixes asyncio.run() silent failure.
        """,
    )

    t4_verify = PythonOperator(
        task_id="verify_results",
        python_callable=verify_results,
    )

    # fetch -> score -> populate history -> verify
    t1_fetch >> t2_score >> t3_history >> t4_verify