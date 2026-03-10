"""
pages/assessment.py — Company Assessment Overview

API response shape (from /scoring/companies/{id}/org-air):
  - dimension_scores: {str: float}           e.g. {"talent": 53.22}
  - path_b_scores:    {str: {score, level, rationale}}
  - ci_lower / ci_upper: floats
  - dimension keys:   data_infrastructure, ai_governance, technology_stack,
                      talent, leadership, use_case_portfolio, culture
"""

import sys
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient
from streamlit_ui.utils.shared import get_level, level_badge, mock_banner, MOCK_ASSESSMENT

st.set_page_config(page_title="Assessment | Org-AI-R", page_icon="📊", layout="wide")

api = APIClient()

# Dimension registry matching the ACTUAL API keys in dimension_scores
DIMENSIONS = [
    {"key": "data_infrastructure", "label": "Data Infrastructure"},
    {"key": "ai_governance",       "label": "AI Governance"},
    {"key": "technology_stack",    "label": "Technology Stack"},
    {"key": "talent",              "label": "Talent"},
    {"key": "leadership",          "label": "Leadership"},
    {"key": "use_case_portfolio",  "label": "Use Case Portfolio"},
    {"key": "culture",             "label": "Culture"},
]

# Evidence breakdown keys → display labels
EVIDENCE_LABELS = {
    "technology_hiring":  "Technology Hiring",
    "digital_presence":   "Digital Presence",
    "innovation_activity":"Innovation Activity",
    "use_case_portfolio": "Use Case Portfolio",
    "ai_governance":      "AI Governance",
    "culture":            "Culture",
    "leadership_signals": "Leadership Signals",
}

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

# ── Fetch ─────────────────────────────────────────────────────────────────────
cache_key = f"assessment_{ticker}"
if fetch or cache_key not in st.session_state:
    company = api.get_company_by_ticker(ticker)
    if not company:
        st.error(f"Company '{ticker}' not found. Add it via Data Management first.")
        st.stop()

    with st.spinner("Fetching Org-AI-R assessment…"):
        data = api.get_org_air_score(company["id"])

    is_mock = False
    if not data:
        data, is_mock = MOCK_ASSESSMENT, True

    st.session_state[cache_key] = (data, is_mock)

data, is_mock = st.session_state[cache_key]
if is_mock:
    mock_banner()

# ── Headline metrics ──────────────────────────────────────────────────────────
st.divider()
org_air = data.get("org_air_score", 0)
lvl     = get_level(org_air)

c1, c2, c3, c4 = st.columns(4)
c1.metric("Org-AI-R Score", f"{org_air:.1f}",                    lvl.label)
c2.metric("VR Score",       f"{data.get('vr_score', 0):.1f}")
c3.metric("HR Score",       f"{data.get('hr_score', 0):.1f}")
c4.metric("Synergy Score",  f"{data.get('synergy_score', 0):.1f}")

# Second row
c5, c6, c7, c8 = st.columns(4)
c5.metric("Confidence",       f"{data.get('confidence', 0)*100:.1f}%")
c6.metric("Evidence Count",   data.get("evidence_count", 0))
c7.metric("Market Cap %ile",  f"{data.get('market_cap_percentile', 0)*100:.0f}%")
c8.metric("Position Factor",  f"{data.get('position_factor', 0):.2f}")

# Confidence interval bar
ci_lo = data.get("ci_lower", 0)
ci_hi = data.get("ci_upper", 0)
st.markdown(f"**95% CI:** `[{ci_lo:.2f}, {ci_hi:.2f}]` &nbsp; width `{ci_hi - ci_lo:.2f} pts`")
ci_width = max(ci_hi - ci_lo, 0.01)
st.progress(max(0.0, min(1.0, (org_air - ci_lo) / ci_width)))

# ── Dimension Breakdown ───────────────────────────────────────────────────────
st.divider()
st.subheader("Dimension Breakdown")
st.caption("VR score = blended path_a + path_b. Path B detail shown where available.")

dim_scores   = data.get("dimension_scores", {})    # {key: float}
path_b       = data.get("path_b_scores", {})        # {key: {score, level, rationale}}

for dim in DIMENSIONS:
    key   = dim["key"]
    label = dim["label"]
    score = float(dim_scores.get(key, 0))
    lvl_d = get_level(score)
    pb    = path_b.get(key, {})                      # path_b detail for this dim

    col_info, col_bar, col_score, col_btn = st.columns([2, 4, 1, 1])

    with col_info:
        st.markdown(f"**{label}**", unsafe_allow_html=True)
        st.markdown(level_badge(score),  unsafe_allow_html=True)
        if pb.get("rationale"):
            st.caption(pb["rationale"])

    with col_bar:
        st.markdown("<div style='padding-top:20px'/>", unsafe_allow_html=True)
        st.progress(int(score) / 100)
        # Show path_b sub-score if different from blended
        if pb.get("score"):
            pb_score = float(pb["score"])
            st.caption(f"Path B: {pb_score:.1f}")

    with col_score:
        st.markdown(
            f"<div style='padding-top:16px;font-size:22px;font-weight:700;"
            f"color:{lvl_d.color};text-align:center'>{score:.1f}</div>",
            unsafe_allow_html=True,
        )

    with col_btn:
        st.markdown("<div style='padding-top:18px'/>", unsafe_allow_html=True)
        if st.button("Justify →", key=f"j_{key}", use_container_width=True):
            st.session_state.drill_company   = ticker
            st.session_state.drill_dimension = key
            st.info("Go to **🔍 Justification** in the sidebar.", icon="ℹ")

    st.markdown("")

# ── Evidence Breakdown ────────────────────────────────────────────────────────
ev_breakdown = data.get("evidence_breakdown", {})
if ev_breakdown:
    st.divider()
    st.subheader("Evidence Breakdown")
    cols = st.columns(len(ev_breakdown))
    for col, (k, v) in zip(cols, ev_breakdown.items()):
        col.metric(EVIDENCE_LABELS.get(k, k.replace("_", " ").title()), v)