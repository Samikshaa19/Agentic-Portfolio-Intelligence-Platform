# streamlit_app.py
import os
import json
import time
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
import streamlit as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from streamlit_ui.utils.theme import apply_page_theme, page_header

st.set_page_config(page_title="SEC Documents", layout="wide")
apply_page_theme()

with st.sidebar:
    st.markdown("""
        <div class="sidebar-title">
            <h2>📄 SEC Collector</h2>
            <p>Download SEC filings via Airflow</p>
        </div>
    """, unsafe_allow_html=True)

DEFAULT_API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000/api/v1")

AIRFLOW_BASE = os.getenv("AIRFLOW_BASE_URL", "http://localhost:8080")
AIRFLOW_USER = os.getenv("AIRFLOW_USER", "admin")
AIRFLOW_PASS = os.getenv("AIRFLOW_PASS", "admin123")
DAG_ID = "sec_edgar_pipeline"


def _pretty(obj: Any) -> str:
    return json.dumps(obj, indent=2, default=str)


def valid_cik(v: str) -> bool:
    return v.isdigit() and len(v) == 10


def trigger_airflow_dag(conf: dict) -> dict:
    url = f"{AIRFLOW_BASE}/api/v1/dags/{DAG_ID}/dagRuns"
    try:
        resp = requests.post(
            url, json={"conf": conf},
            auth=(AIRFLOW_USER, AIRFLOW_PASS), timeout=30,
        )
        if resp.status_code >= 400:
            return {"_error": resp.text, "_status": resp.status_code}
        return resp.json()
    except requests.exceptions.RequestException as e:
        return {"_error": str(e), "_status": 0}


def get_dag_run_status(run_id: str) -> dict:
    url = f"{AIRFLOW_BASE}/api/v1/dags/{DAG_ID}/dagRuns/{run_id}"
    try:
        resp = requests.get(url, auth=(AIRFLOW_USER, AIRFLOW_PASS), timeout=15)
        if resp.status_code >= 400:
            return {"_error": resp.text, "_status": resp.status_code}
        return resp.json()
    except requests.exceptions.RequestException as e:
        return {"_error": str(e)}


def get_task_instances(run_id: str) -> list:
    url = f"{AIRFLOW_BASE}/api/v1/dags/{DAG_ID}/dagRuns/{run_id}/taskInstances"
    try:
        resp = requests.get(url, auth=(AIRFLOW_USER, AIRFLOW_PASS), timeout=15)
        if resp.status_code == 200:
            return resp.json().get("task_instances", [])
    except Exception:
        pass
    return []


def get_xcom_s3_keys(run_id: str) -> list:
    """Fetch the S3 keys that were uploaded in this specific DAG run via XCom."""
    import ast
    url = (
        f"{AIRFLOW_BASE}/api/v1/dags/{DAG_ID}/dagRuns/{run_id}"
        f"/taskInstances/upload_to_s3/xcomEntries/uploaded_s3_keys"
    )
    try:
        resp = requests.get(url, auth=(AIRFLOW_USER, AIRFLOW_PASS), timeout=15)
        if resp.status_code != 200:
            return []
        value = resp.json().get("value", [])
        if not isinstance(value, str):
            # Already a list (future Airflow versions may deserialise it)
            return value if value else []
        # Airflow stores XCom as Python repr (single-quoted), not JSON.
        # Try JSON first; fall back to ast.literal_eval for single-quoted lists.
        try:
            return json.loads(value) or []
        except json.JSONDecodeError:
            return ast.literal_eval(value) or []
    except Exception:
        pass
    return []


def get_already_downloaded(api_base: str, ticker: str, filing_types: list) -> list:
    """Ask the backend what accession numbers are already in Snowflake."""
    try:
        params = {"ticker": ticker}
        for ft in filing_types:
            params.setdefault("filing_types", []).append(ft)
        resp = requests.get(
            f"{api_base}/documents/sec-edgar/already-downloaded",
            params=params, timeout=15,
        )
        if resp.status_code == 200:
            return resp.json().get("downloaded", [])
    except Exception:
        pass
    return []


# ── UI ────────────────────────────────────────────────────────────────────────

page_header(
    "SEC EDGAR Evidence Collector",
    "Download SEC filings and store them via the FastAPI backend (Case Study 2)"
)

api_base = st.text_input("API Base URL", DEFAULT_API_BASE)

company_id = st.text_input("Company UUID", placeholder="Paste UUID from /companies")

ticker = st.text_input("Ticker (optional)", value="", placeholder="AAPL").strip()

cik = st.text_input("CIK (optional, 10 digits)", value="", placeholder="0000320193").strip()

filing_types = st.multiselect(
    "Filing types",
    options=["10-K", "10-Q", "8-K", "DEF 14A"],
    default=["10-K"]
)

after_date = st.date_input("Download filings after", value=date(2023, 1, 1))

limit = st.number_input("Max filings per type", min_value=1, max_value=50, value=2, step=1)

include_pdf = st.checkbox(
    "Include PDF versions (slower, may take several minutes for large filings)",
    value=False,
)

# ── What's already downloaded preview ────────────────────────────────────────

if ticker and filing_types:
    with st.expander("📋 What's already downloaded for this ticker", expanded=False):
        if st.button("Check existing downloads", key="check_existing"):
            with st.spinner("Checking Snowflake..."):
                existing = get_already_downloaded(api_base, ticker.upper(), filing_types)
            if not existing:
                st.info(
                    f"Nothing downloaded yet for **{ticker.upper()}** "
                    f"({', '.join(filing_types)}). "
                    "Run the pipeline below to start."
                )
            else:
                st.success(f"**{len(existing)}** filing(s) already in your database:")
                for e in existing:
                    year = e.get("year") or "unknown year"
                    st.caption(
                        f"  `{e['filing_type']}` — "
                        f"Accession: `{e['accession_number']}` — "
                        f"Year: `{year}` — "
                        f"Stored date: `{e.get('filing_date', '—')}`"
                    )
                st.info(
                    "When you run the pipeline, these will be **skipped automatically**. "
                    "Only new filings not in this list will be downloaded."
                )

st.divider()

st.info(
    "**How this works:**\n\n"
    "1. The Airflow pipeline fetches filings from SEC EDGAR matching your filters "
    "and stores them in S3 + Snowflake.\n\n"
    "2. Filings already downloaded (shown above) are **automatically skipped** — "
    "you always get only new ones.\n\n"
    "3. After the pipeline completes, a ZIP of **only the new files from this run** "
    "is ready to download."
)

# ── Main download button ──────────────────────────────────────────────────────

if st.button("⬇️ Download SEC Filings", type="primary"):
    if not company_id.strip():
        st.error("Company UUID is required.")
        st.stop()
    if not filing_types:
        st.error("Select at least one filing type.")
        st.stop()
    if not ticker and not cik:
        st.error("Provide either Ticker or CIK.")
        st.stop()
    if cik and not valid_cik(cik):
        st.error("CIK must be exactly 10 digits (including leading zeros).")
        st.stop()

    resolved_ticker = ticker.upper() if ticker else cik

    dag_conf = {
        "company_id": company_id.strip(),
        "filing_types": filing_types,
        "after": after_date.isoformat(),
        "limit": int(limit),
        "include_pdf": include_pdf,
    }
    if ticker:
        dag_conf["ticker"] = ticker.upper()
    if cik:
        dag_conf["cik"] = cik

    # ── Step 1: Trigger the Airflow DAG ──────────────────────────────────────
    with st.spinner("Triggering Airflow pipeline..."):
        trigger_result = trigger_airflow_dag(dag_conf)

    if "_error" in trigger_result:
        st.error(f"Failed to trigger DAG ({trigger_result.get('_status')})")
        st.code(trigger_result["_error"])
        st.stop()

    run_id = trigger_result.get("dag_run_id")
    st.success(f"Airflow DAG triggered — Run ID: `{run_id}`")
    st.caption(f"Monitor in Airflow UI: {AIRFLOW_BASE}/dags/{DAG_ID}/grid")

    # ── Step 2: Poll for completion ───────────────────────────────────────────
    POLL_INTERVAL = 10
    MAX_WAIT = 600

    status_box = st.empty()
    task_box = st.empty()
    final_state = None
    elapsed = 0

    TASK_STATE_ICONS = {
        "success": "✅", "running": "⏳", "failed": "❌",
        "upstream_failed": "⛔", "skipped": "⏭️", "queued": "🔵", "none": "⬜",
    }

    while elapsed < MAX_WAIT:
        time.sleep(POLL_INTERVAL)
        elapsed += POLL_INTERVAL

        run_info = get_dag_run_status(run_id)
        state = run_info.get("state", "unknown")
        status_box.info(f"Pipeline state: **{state.upper()}** ({elapsed}s elapsed)")

        tasks = get_task_instances(run_id)
        if tasks:
            import pandas as pd
            task_rows = [{
                "Task": t.get("task_id"),
                "State": f"{TASK_STATE_ICONS.get(t.get('state', 'none'), '⬜')} {t.get('state', 'none')}",
                "Duration": f"{t.get('duration') or 0:.0f}s" if t.get("duration") else "-",
            } for t in tasks]
            task_box.dataframe(pd.DataFrame(task_rows), hide_index=True, use_container_width=True)

        if state in ("success", "failed", "upstream_failed"):
            final_state = state
            break

    status_box.empty()

    # ── Step 3: Show result ───────────────────────────────────────────────────
    if final_state == "success":
        st.success("Pipeline finished successfully!")

        # Fetch exactly which S3 keys were uploaded THIS run via XCom
        with st.spinner("Fetching list of newly uploaded files..."):
            new_s3_keys = get_xcom_s3_keys(run_id)

        if not new_s3_keys:
            st.warning(
                "**No new filings were uploaded this run.**\n\n"
                "This means all filings matching your filters were already in your database "
                "(duplicates are automatically skipped).\n\n"
                "**To get new files try:**\n"
                "- Change the filing type (e.g. switch from 10-K to 10-Q)\n"
                "- Change the ticker to a different company\n"
                "- The company may not have new filings after your selected date"
            )
        else:
            st.success(
                f"**{len(new_s3_keys)} new filing(s)** downloaded this run "
                f"(duplicates were automatically skipped):"
            )
            for k in new_s3_keys:
                # Extract readable info from the S3 key
                # format: sec/NVDA/10-K/0001045810-24-000029/full-submission.txt
                parts = k.split("/")
                if len(parts) >= 4:
                    filing_type_label = parts[2]
                    accession = parts[3]
                    import re
                    m = re.match(r"^\d{10}-(\d{2})-\d{6}$", accession)
                    year = (2000 + int(m.group(1))) if m and int(m.group(1)) <= 29 else (
                        1900 + int(m.group(1)) if m else "unknown"
                    )
                    st.caption(f"  `{filing_type_label}` — Accession: `{accession}` — Year: `{year}`")
                else:
                    st.caption(f"  `{k}`")

            st.info(
                "Next time you run with the same filters, these filings will be skipped "
                "and the pipeline will look for the next undownloaded ones."
            )

            # Build ZIP from only this run's files
            spinner_text = "Building ZIP from new files only..."
            if include_pdf:
                spinner_text += " (generating PDFs too)..."

            with st.spinner(spinner_text):
                try:
                    key_params = "&".join(
                        f"s3_keys={requests.utils.quote(k, safe='')}"
                        for k in new_s3_keys
                    )
                    zip_url = (
                        f"{api_base}/documents/sec-edgar/download-zip-by-keys"
                        f"?ticker={resolved_ticker}"
                        f"&include_pdf={'true' if include_pdf else 'false'}"
                        f"&{key_params}"
                    )
                    zip_response = requests.get(zip_url, timeout=300)

                    if zip_response.status_code == 200:
                        st.download_button(
                            label=f"⬇️ Download {len(new_s3_keys)} New Filing(s) as ZIP",
                            data=zip_response.content,
                            file_name=f"{resolved_ticker}_new_filings_{date.today()}.zip",
                            mime="application/zip",
                            use_container_width=True,
                        )
                        msg = "ZIP contains only filings from this run."
                        if include_pdf:
                            msg += " Includes both .txt and .pdf versions."
                        st.success(msg)
                    else:
                        st.error(f"Failed to build ZIP (Status: {zip_response.status_code})")
                        try:
                            st.code(_pretty(zip_response.json()), language="json")
                        except Exception:
                            st.code(zip_response.text)

                except requests.exceptions.Timeout:
                    st.error("ZIP request timed out. Try reducing the limit.")
                except requests.exceptions.RequestException as e:
                    st.error(f"Network error: {str(e)}")

    elif final_state is not None:
        st.error(f"Pipeline ended with state: **{final_state}**")
        st.info(f"Check Airflow UI: {AIRFLOW_BASE}/dags/{DAG_ID}/grid")
    else:
        st.warning(f"Pipeline still running after {MAX_WAIT}s.")
        st.info(f"Check Airflow UI: {AIRFLOW_BASE}/dags/{DAG_ID}/grid")