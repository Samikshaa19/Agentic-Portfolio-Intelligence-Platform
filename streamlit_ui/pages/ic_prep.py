"""
pages/ic_prep.py — IC Meeting Prep Package

Uses:  APIClient.get_ic_prep()  (new method added to api_client.py)
       utils/shared.py
"""

import sys
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient
from streamlit_ui.utils.shared import (
    get_level, level_badge, mock_banner,
    MOCK_IC_PREP,
)

st.set_page_config(page_title="IC Prep | Org-AI-R", page_icon="📋", layout="wide")

api = APIClient()

REC_ICON = {"Strong Buy": "🟢", "Buy": "🔵", "Hold": "🟡", "Sell": "🔴"}

st.title("📋 IC Meeting Prep")
st.caption("Full Investment Committee package — justification across all 7 dimensions.")

# ── Input ─────────────────────────────────────────────────────────────────────
col_input, col_btn = st.columns([3, 1])
with col_input:
    ticker = st.text_input("Ticker", placeholder="e.g. NVDA", label_visibility="collapsed").upper()
with col_btn:
    prepare = st.button("Prepare IC Package", type="primary", use_container_width=True)

if not ticker:
    st.info("Enter a ticker symbol and click **Prepare IC Package**.")
    st.stop()

# ── Fetch ─────────────────────────────────────────────────────────────────────
cache_key = f"ic_prep_{ticker}"
if prepare or cache_key not in st.session_state:
    company = api.get_company_by_ticker(ticker)
    company_id = company["id"] if company else ticker

    with st.spinner("Running justification for all 7 dimensions — this may take 30–60 s…"):
        data = api.get_ic_prep(company_id)

    is_mock = False
    if not data:
        data    = {**MOCK_IC_PREP, "company_id": ticker}
        is_mock = True

    st.session_state[cache_key] = (data, is_mock)

pkg, is_mock = st.session_state[cache_key]
if is_mock:
    mock_banner()

# ── Headline ──────────────────────────────────────────────────────────────────
st.divider()
rec  = pkg.get("recommendation", "—")
icon = REC_ICON.get(rec, "⚪")

c1, c2, c3 = st.columns(3)
c1.metric("Company",         pkg.get("company_id", ticker))
c2.metric("Org-AI-R Score",  f"{pkg.get('overall_score', 0):.1f}")
c3.metric("IC Recommendation", f"{icon}  {rec}")
st.markdown(level_badge(pkg.get("overall_score", 0)), unsafe_allow_html=True)

# ── Strengths / Risks ─────────────────────────────────────────────────────────
st.divider()
col_s, col_r = st.columns(2)
with col_s:
    st.subheader("💪 Key Strengths")
    for s in pkg.get("strengths", []):
        st.success(s)
with col_r:
    st.subheader("⚠ Key Risks")
    for r in pkg.get("risks", []):
        st.error(r)

# ── Per-dimension accordion ───────────────────────────────────────────────────
st.divider()
st.subheader("Dimension Deep-Dives")

for dim in pkg.get("dimensions", []):
    score = dim.get("score", 0)
    lvl   = get_level(score)
    header = f"{dim.get('label', dim.get('key', ''))} — **{score}** {level_badge(score)}"
    with st.expander(header, expanded=False):
        st.progress(int(score) / 100)
        st.markdown(dim.get("summary", ""))
        if dim.get("gap"):
            st.warning(f"**Gap:** {dim['gap']}", icon="⚠")