"""
pages/justification.py — RAG Score Justification

Uses:  APIClient.get_justification()  (new method added to api_client.py)
       utils/shared.py
"""

import sys
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient
from streamlit_ui.utils.shared import (
    DIMENSIONS, DIM_KEYS, DIM_LABELS, DIM_KEY_TO_LABEL,
    get_level, level_badge, confidence_chip, mock_banner,
    MOCK_JUSTIFICATION,
)

st.set_page_config(page_title="Justification | Org-AI-R", page_icon="🔍", layout="wide")

api = APIClient()

st.title("🔍 Score Justification")
st.caption("RAG-powered explanation of why a company received a specific dimension score.")

# ── Input — pre-filled from Assessment drill-down ─────────────────────────────
col1, col2, col3 = st.columns([2, 3, 2])
with col1:
    ticker = st.text_input(
        "Ticker",
        value=st.session_state.get("drill_company", ""),
        placeholder="e.g. NVDA",
    ).upper()
with col2:
    prefill = st.session_state.get("drill_dimension", DIM_KEYS[0])
    idx     = DIM_KEYS.index(prefill) if prefill in DIM_KEYS else 0
    dimension = st.selectbox(
        "Dimension",
        options=DIM_KEYS,
        format_func=lambda k: DIM_KEY_TO_LABEL[k],
        index=idx,
    )
with col3:
    st.markdown("<div style='padding-top:28px'/>", unsafe_allow_html=True)
    generate = st.button("Generate Justification", type="primary", use_container_width=True)

if not ticker:
    st.info("Enter a ticker and select a dimension, then click **Generate Justification**.")
    st.stop()

# ── Fetch ─────────────────────────────────────────────────────────────────────
cache_key = f"justify_{ticker}_{dimension}"
if generate or (cache_key not in st.session_state and st.session_state.get("drill_company")):
    # Consume the drill-down state
    st.session_state.drill_company   = ""
    st.session_state.drill_dimension = ""

    company = api.get_company_by_ticker(ticker)
    company_id = company["id"] if company else ticker  # fallback to ticker as ID

    with st.spinner("Retrieving evidence and generating justification…"):
        data = api.get_justification(company_id, dimension)

    is_mock = False
    if not data:
        data    = {**MOCK_JUSTIFICATION, "dimension": dimension}
        is_mock = True

    st.session_state[cache_key] = (data, is_mock)

if cache_key not in st.session_state:
    st.info("Click **Generate Justification** to run the RAG pipeline.")
    st.stop()

j, is_mock = st.session_state[cache_key]
if is_mock:
    mock_banner()

lvl = get_level(j.get("score", 0))

# ── Score + gap ───────────────────────────────────────────────────────────────
st.divider()
col_score, col_gap = st.columns([1, 2])

with col_score:
    st.metric(
        label=DIM_KEY_TO_LABEL.get(j.get("dimension", dimension), dimension),
        value=j.get("score", "—"),
    )
    st.markdown(level_badge(j.get("score", 0)), unsafe_allow_html=True)
    st.progress(int(j.get("score", 0)) / 100)

with col_gap:
    st.markdown("**Gap to Next Level**")
    st.warning(j.get("gap_to_next_level", "N/A"), icon="⚠")

# ── LLM summary ───────────────────────────────────────────────────────────────
st.divider()
st.subheader("LLM-Generated Summary")
st.markdown(j.get("summary", ""))

# ── Rubric match ──────────────────────────────────────────────────────────────
rubric = j.get("rubric_match")
if rubric:
    st.divider()
    st.subheader("Rubric Criteria Match")
    col_met, col_miss = st.columns(2)
    with col_met:
        st.markdown("**✅ Criteria Met**")
        for c in rubric.get("current_criteria", []):
            st.success(c)
    with col_miss:
        st.markdown("**❌ Criteria Missing**")
        for c in rubric.get("missing_criteria", []):
            st.error(c)

# ── Cited evidence ────────────────────────────────────────────────────────────
st.divider()
evidence = j.get("cited_evidence", [])
st.subheader(f"Cited Evidence ({len(evidence)} sources)")

for ev in evidence:
    conf     = ev.get("confidence", 0)
    conf_pct = round(conf * 100)
    border   = "#22c55e" if conf_pct >= 85 else "#eab308" if conf_pct >= 70 else "#ef4444"
    st.markdown(
        f"""
        <div style="border-left:3px solid {border};padding:10px 16px;
                    margin-bottom:12px;background:#1e293b;border-radius:0 6px 6px 0;">
          <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
            <span style="color:#94a3b8;font-size:12px;font-weight:600;">{ev.get('source','—')}</span>
            <span style="font-size:12px;">{confidence_chip(conf)} confidence</span>
          </div>
          <div style="color:#cbd5e1;font-size:14px;line-height:1.6;">{ev.get('text','')}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )