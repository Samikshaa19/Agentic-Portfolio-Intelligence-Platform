"""
pages/assessment.py — Company Assessment Overview

Uses:  APIClient.get_org_air_score()  (already in api_client.py)
       utils/shared.py                (DIMENSIONS, get_level, level_badge)
"""

import sys
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient
from streamlit_ui.utils.shared import (
    DIMENSIONS, DIM_KEY_TO_LABEL,
    get_level, level_badge, mock_banner,
    MOCK_ASSESSMENT,
)

st.set_page_config(page_title="Assessment | Org-AI-R", page_icon="📊", layout="wide")

api = APIClient()

st.title("📊 Company Assessment")
st.caption("Full Org-AI-R score breakdown across all 7 AI-readiness dimensions.")

# ── Input ─────────────────────────────────────────────────────────────────────
col_input, col_btn = st.columns([3, 1])
with col_input:
    ticker = st.text_input("Ticker", placeholder="e.g. NVDA", label_visibility="collapsed").upper()
with col_btn:
    fetch = st.button("Fetch Assessment", type="primary", use_container_width=True)

if not ticker:
    st.info("Enter a ticker symbol above to fetch the assessment.")
    st.stop()

# ── Fetch (cached per ticker) ─────────────────────────────────────────────────
cache_key = f"assessment_{ticker}"
if fetch or cache_key not in st.session_state:
    # 1. Resolve ticker → company_id via existing helper
    company = api.get_company_by_ticker(ticker)
    if not company:
        st.error(f"Company '{ticker}' not found. Add it via Data Management first.")
        st.stop()
    company_id = company["id"]

    with st.spinner("Fetching Org-AI-R assessment…"):
        data = api.get_org_air_score(company_id)

    is_mock = False
    if not data:
        data    = {**MOCK_ASSESSMENT, "company_id": ticker}
        is_mock = True

    st.session_state[cache_key] = (data, is_mock)

data, is_mock = st.session_state[cache_key]
if is_mock:
    mock_banner()

# ── Headline metrics ──────────────────────────────────────────────────────────
st.divider()
lvl = get_level(data.get("org_air_score", 0))

c1, c2, c3, c4 = st.columns(4)
c1.metric("Org-AI-R Score", f"{data.get('org_air_score', 0):.1f}", lvl.label)
c2.metric("VR Score",       f"{data.get('vr_score', 0):.1f}")
c3.metric("HR Score",       f"{data.get('hr_score', 0):.1f}")
c4.metric("Synergy Score",  f"{data.get('synergy_score', 0):.1f}")

# Confidence interval
ci = data.get("confidence_interval", [0, 0])
st.markdown(
    f"**95% CI:** `[{ci[0]:.1f}, {ci[1]:.1f}]` &nbsp; width `{ci[1]-ci[0]:.1f} pts`",
    unsafe_allow_html=True,
)
oa = data.get("org_air_score", 0)
ci_width = max(ci[1] - ci[0], 1)
st.progress(max(0.0, min(1.0, (oa - ci[0]) / ci_width)))

# ── Dimension breakdown ───────────────────────────────────────────────────────
st.divider()
st.subheader("Dimension Breakdown")

dim_scores = data.get("dimension_scores", {})
for dim in DIMENSIONS:
    key   = dim["key"]
    label = dim["label"]
    ds    = dim_scores.get(key, {})
    score = ds.get("score", 0)
    evid  = ds.get("evidence_count", 0)
    lvl_d = get_level(score)

    col_info, col_bar, col_score, col_btn = st.columns([2, 4, 1, 1])
    with col_info:
        st.markdown(
            f"**{label}**<br>{level_badge(score)}",
            unsafe_allow_html=True,
        )
        if evid:
            st.caption(f"{evid} sources")
    with col_bar:
        st.markdown("<div style='padding-top:20px'/>", unsafe_allow_html=True)
        st.progress(int(score) / 100)
    with col_score:
        st.markdown(
            f"<div style='padding-top:16px;font-size:22px;font-weight:700;"
            f"color:{lvl_d.color};text-align:center'>{score}</div>",
            unsafe_allow_html=True,
        )
    with col_btn:
        st.markdown("<div style='padding-top:18px'/>", unsafe_allow_html=True)
        if st.button("Justify →", key=f"j_{key}", use_container_width=True):
            st.session_state.drill_company   = ticker
            st.session_state.drill_dimension = key
            st.info("Go to **🔍 Justification** in the sidebar.", icon="ℹ")

    st.markdown("")