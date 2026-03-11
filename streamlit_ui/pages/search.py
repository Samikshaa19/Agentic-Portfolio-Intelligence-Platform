"""
pages/search.py — Evidence Search (Hybrid RAG)

Uses:  APIClient.search_evidence()  (new method added to api_client.py)
       utils/shared.py
"""

import sys
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient
from streamlit_ui.utils.shared import (
    DIMENSIONS, DIM_KEY_TO_LABEL, DIM_KEYS,
    confidence_chip, mock_banner,
    MOCK_SEARCH_RESULTS,
)

st.set_page_config(page_title="Evidence Search | Org-AI-R", page_icon="🔎", layout="wide")

api = APIClient()

st.title("🔎 Evidence Search")
st.caption("Hybrid search (Dense + BM25 RRF) across all indexed CS2 evidence chunks.")

# ── Query + filters ───────────────────────────────────────────────────────────
query = st.text_input("Search query", placeholder="e.g. data pipeline capabilities, AI talent hiring")

with st.expander("Filters", expanded=True):
    col1, col2, col3 = st.columns(3)
    with col1:
        ticker     = st.text_input("Ticker (optional)", placeholder="NVDA").upper()
    with col2:
        dim_opts   = ["All Dimensions"] + DIM_KEYS
        dim_choice = st.selectbox(
            "Dimension",
            dim_opts,
            format_func=lambda k: "All Dimensions" if k == "All Dimensions" else DIM_KEY_TO_LABEL[k],
        )
        dimension = "" if dim_choice == "All Dimensions" else dim_choice
    with col3:
        min_conf = st.slider("Min Confidence", 0.0, 1.0, 0.60, 0.05, format="%.0f%%")

search = st.button("Search", type="primary", disabled=not bool(query))

# ── Execute ───────────────────────────────────────────────────────────────────
cache_key = f"search_{query}_{ticker}_{dimension}_{min_conf}"
if search and query:
    company_id = ""
    if ticker:
        company = api.get_company_by_ticker(ticker)
        company_id = company["id"] if company else ticker

    with st.spinner("Searching evidence store…"):
        data = api.search_evidence(query, company_id, dimension, min_conf)

    # Handle guardrail error
    if isinstance(data, dict) and "_error" in data:
        st.error(f" Search blocked: {data['_error']}")
        st.stop()

    is_mock   = False
    results   = data.get("results", data) if isinstance(data, dict) else data or []
    if not results:
        results = [
            r for r in MOCK_SEARCH_RESULTS
            if (not dimension or r["dimension"] == dimension)
        ]
        is_mock = True

    st.session_state[cache_key] = (results, is_mock)

if cache_key not in st.session_state:
    st.info("Enter a query and click **Search** to retrieve evidence chunks.")
    st.stop()

results, is_mock = st.session_state[cache_key]
if is_mock:
    mock_banner()

# ── Results ───────────────────────────────────────────────────────────────────
st.divider()
st.markdown(f"**{len(results)} result(s)**")

if not results:
    st.warning("No evidence matched your query. Try broader terms or remove filters.")
    st.stop()

for r in results:
    conf     = r.get("confidence", r.get("score", 0))
    conf_pct = round(conf * 100)
    dim_lbl  = DIM_KEY_TO_LABEL.get(r.get("dimension", ""), r.get("dimension", ""))
    border   = "#22c55e" if conf_pct >= 85 else "#eab308" if conf_pct >= 70 else "#ef4444"
    dim_tag  = (
        f'<span style="background:#6366f122;color:#a5b4fc;border:1px solid #6366f144;'
        f'border-radius:4px;padding:2px 8px;font-size:11px;">{dim_lbl}</span>'
        if dim_lbl else ""
    )
    st.markdown(
        f"""
        <div style="border-left:3px solid {border};padding:12px 16px;
                    margin-bottom:14px;background:#1e293b;border-radius:0 6px 6px 0;">
          <div style="display:flex;justify-content:space-between;
                      align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px;">
            <div style="display:flex;gap:10px;align-items:center;">
              <span style="color:#94a3b8;font-size:12px;font-weight:600;">{r.get('source_type','—')}</span>
              {dim_tag}
            </div>
            <span style="font-size:12px;">{confidence_chip(conf)} confidence</span>
          </div>
          <div style="color:#cbd5e1;font-size:14px;line-height:1.6;">{r.get('content','')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )