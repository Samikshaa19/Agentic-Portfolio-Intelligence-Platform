"""
pages/justification.py — RAG Score Justification

Flow:
  1. Resolve ticker → company_id
  2. GET /api/v1/scoring/companies/{id}/dimensions → score + level + rationale
  3. POST /api/v1/justify with full JustifyRequest payload
"""

import sys
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient
from streamlit_ui.utils.shared import (
    DIM_KEYS, DIM_KEY_TO_LABEL,
    get_level, level_badge, confidence_chip,
)

st.set_page_config(page_title="Justification | Org-AI-R", page_icon="🔍", layout="wide")

api = APIClient()

LEVEL_NAMES = {1: "Nascent", 2: "Developing", 3: "Capable", 4: "Advanced", 5: "Excellent"}

def _score_to_level(score: float) -> int:
    if score < 20: return 1
    if score < 40: return 2
    if score < 60: return 3
    if score < 80: return 4
    return 5

def _parse_level_from_str(level_str: str) -> int:
    for i in range(1, 6):
        if f"LEVEL_{i}" in str(level_str):
            return i
    try:
        return int(str(level_str).strip()[-1])
    except (ValueError, IndexError):
        return 3

# ─────────────────────────────────────────────────────────────────────────────

st.title("🔍 Score Justification")
st.caption("RAG-powered explanation of why a company received a specific dimension score.")

col1, col2, col3, col4 = st.columns([2, 3, 1, 1])
with col1:
    ticker = st.text_input(
        "Ticker",
        value=st.session_state.get("drill_company", ""),
        placeholder="e.g. NVDA",
    ).upper()
with col2:
    prefill   = st.session_state.get("drill_dimension", DIM_KEYS[0])
    idx       = DIM_KEYS.index(prefill) if prefill in DIM_KEYS else 0
    dimension = st.selectbox(
        "Dimension",
        options=DIM_KEYS,
        format_func=lambda k: DIM_KEY_TO_LABEL[k],
        index=idx,
    )
with col3:
    st.markdown("<div style='padding-top:28px'/>", unsafe_allow_html=True)
    use_streaming = st.checkbox("Stream", value=True, help="Stream LLM response in real-time")
with col4:
    st.markdown("<div style='padding-top:28px'/>", unsafe_allow_html=True)
    generate = st.button("Generate", type="primary", use_container_width=True)

if not ticker:
    st.info("Enter a ticker and dimension, then click **Generate Justification**.")
    st.stop()

# ── Fetch ─────────────────────────────────────────────────────────────────────
cache_key = f"justify_{ticker}_{dimension}"
auto_run  = cache_key not in st.session_state and st.session_state.get("drill_company")

if generate or auto_run:
    st.session_state.drill_company   = ""
    st.session_state.drill_dimension = ""

    company = api.get_company_by_ticker(ticker)
    if not company:
        st.error(f"Company '{ticker}' not found. Add it via Data Management first.")
        st.stop()
    company_id = company["id"]

    # Step 1 — fetch dimension scores from CS3
    with st.spinner("Fetching dimension scores…"):
        dim_data = api.get_dimension_scores(company_id)

    if not dim_data:
        st.error("Failed to fetch dimension scores from the scoring API. Is the server running?")
        st.stop()

    path_b    = dim_data.get("path_b_scores", {})
    org_air   = dim_data.get("dimension_scores", {})
    pb_dim    = path_b.get(dimension, {})

    org_air_val = org_air.get(dimension, 0.0)
    # org_air values can be float OR dict depending on endpoint
    if isinstance(org_air_val, dict):
        org_air_val = org_air_val.get("score", 0.0)
    raw_score = float(pb_dim.get("score") or org_air_val or 0.0)
    level           = _parse_level_from_str(pb_dim.get("level", "")) or _score_to_level(raw_score)
    level_name      = LEVEL_NAMES.get(level, "Capable")
    rubric_criteria = pb_dim.get("rationale") or f"Level {level} ({level_name}) assessment"
    rubric_keywords = [w.lower() for w in rubric_criteria.replace(",", "").split()
                       if len(w) > 4][:10]

    # Step 2 — call justify (streaming or non-streaming)
    if use_streaming:
        # SSE Streaming version
        progress_placeholder = st.empty()
        summary_placeholder = st.empty()

        full_summary = ""
        final_data = {
            "company_id": company_id,
            "dimension": dimension,
            "score": raw_score,
            "level": level,
            "level_name": level_name,
            "cited_evidence": [],
            "gaps": [],
            "evidence_strength": "moderate",
            "summary": ""
        }

        for event_type, event_data in api.get_justification_stream(
            company_id      = company_id,
            dimension       = dimension,
            score           = raw_score,
            level           = level,
            level_name      = level_name,
            rubric_criteria = rubric_criteria,
            rubric_keywords = rubric_keywords,
        ):
            # Update progress messages
            if event_type == 'progress':
                progress_placeholder.info(f"🔄 {event_data.get('message', '')}")

            # Stream LLM tokens
            elif event_type == 'token':
                full_summary += event_data.get('token', '')
                summary_placeholder.markdown(full_summary)

            # Complete event with final data
            elif event_type == 'complete':
                final_data['summary'] = event_data.get('summary', full_summary)
                final_data['cited_evidence'] = event_data.get('cited_evidence', [])
                final_data['gaps'] = event_data.get('gaps', [])
                final_data['evidence_strength'] = event_data.get('evidence_strength', 'moderate')
                progress_placeholder.success("✅ Justification complete!")

            # Error handling
            elif event_type == 'error':
                st.error(f"❌ Error: {event_data.get('error', 'Unknown error')}")
                st.stop()

        # Clear progress only, keep summary visible
        progress_placeholder.empty()

        # Use streamed data directly (don't reload!)
        data = final_data

    else:
        # Non-streaming version (original)
        with st.spinner("Retrieving evidence and generating justification…"):
            data = api.get_justification(
                company_id      = company_id,
                dimension       = dimension,
                score           = raw_score,
                level           = level,
                level_name      = level_name,
                rubric_criteria = rubric_criteria,
                rubric_keywords = rubric_keywords,
            )

    if not data:
        st.error(
            "`/api/v1/justify` returned no data. "
            "Check that the RAG pipeline is running and ChromaDB has indexed evidence."
        )
        st.stop()

    st.session_state[cache_key] = data

if cache_key not in st.session_state:
    st.info("Click **Generate Justification** to run the RAG pipeline.")
    st.stop()

j = st.session_state[cache_key]
score = j.get("score", 0)
lvl   = get_level(score)

# ── Score + gap ───────────────────────────────────────────────────────────────
st.divider()
col_score, col_gap = st.columns([1, 2])
with col_score:
    st.metric(label=DIM_KEY_TO_LABEL.get(j.get("dimension", dimension), dimension), value=score)
    st.markdown(level_badge(score), unsafe_allow_html=True)
    st.progress(int(score) / 100)
with col_gap:
    st.markdown("**Gap to Next Level**")
    gaps = j.get("gaps", [])
    if gaps:
        for g in gaps:
            st.warning(g, icon="⚠")
    else:
        st.warning(j.get("gap_to_next_level", "No gap data available."), icon="⚠")

# ── Evidence strength ─────────────────────────────────────────────────────────
if j.get("evidence_strength"):
    st.info(f"**Evidence Strength:** {j['evidence_strength']}", icon="📊")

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

if not evidence:
    st.info("No cited evidence returned from the pipeline.")

for ev in evidence:
    conf     = ev.get("relevance_score", ev.get("confidence", 0))
    conf_pct = round(conf * 100)
    border   = "#22c55e" if conf_pct >= 85 else "#eab308" if conf_pct >= 70 else "#ef4444"
    kw_tags  = " ".join(
        f'<span style="background:#1e3a5f;color:#60a5fa;border-radius:3px;'
        f'padding:1px 6px;font-size:11px;">{k}</span>'
        for k in ev.get("keywords_matched", [])
    )
    st.markdown(
        f"""
        <div style="border-left:3px solid {border};padding:10px 16px;
                    margin-bottom:12px;background:#1e293b;border-radius:0 6px 6px 0;">
          <div style="display:flex;justify-content:space-between;margin-bottom:6px;">
            <span style="color:#94a3b8;font-size:12px;font-weight:600;">
              {ev.get('source', ev.get('doc_id', '—'))}
            </span>
            <span style="font-size:12px;">{confidence_chip(conf)} relevance</span>
          </div>
          <div style="color:#cbd5e1;font-size:14px;line-height:1.6;margin-bottom:6px;">
            {ev.get('content', ev.get('text', ''))}
          </div>
          <div style="margin-top:4px;">{kw_tags}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )