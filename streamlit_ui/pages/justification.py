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

st.set_page_config(page_title="Justification | Org-AI-R", layout="wide")

# ── Home.py Dark Theme ─────────────────────────────────────────────────────────
st.markdown("""
    <style>
        :root {
            --bg-primary: #0f172a;
            --bg-secondary: #1e293b;
            --bg-tertiary: #334155;
            --card-bg: #1e293b;

            --gradient-purple: linear-gradient(135deg, #c084fc 0%, #8b5cf6 100%);
            --gradient-pink: linear-gradient(135deg, #ec4899 0%, #be185d 100%);
            --gradient-cyan: linear-gradient(135deg, #06b6d4 0%, #0891b2 100%);
            --gradient-emerald: linear-gradient(135deg, #10b981 0%, #059669 100%);
            --gradient-hero: linear-gradient(135deg, #8b5cf6 0%, #ec4899 50%, #06b6d4 100%);

            --text-primary: #f1f5f9;
            --text-secondary: #cbd5e1;
            --text-muted: #94a3b8;

            --accent-purple: #c084fc;
            --accent-cyan: #06b6d4;
            --accent-emerald: #10b981;

            --shadow-glow: 0 0 20px rgba(192, 132, 252, 0.3);
            --shadow-card: 0 8px 16px rgba(0, 0, 0, 0.4);
            --shadow-card-hover: 0 12px 24px rgba(0, 0, 0, 0.5);
        }

        .stApp {
            background: var(--bg-primary);
            background-image:
                radial-gradient(at 0% 0%, rgba(139, 92, 246, 0.1) 0px, transparent 50%),
                radial-gradient(at 100% 0%, rgba(236, 72, 153, 0.1) 0px, transparent 50%),
                radial-gradient(at 100% 100%, rgba(6, 182, 212, 0.1) 0px, transparent 50%),
                radial-gradient(at 0% 100%, rgba(139, 92, 246, 0.1) 0px, transparent 50%);
        }

        .main .block-container {
            padding: 1.5rem 2rem 3rem 2rem;
            max-width: 1400px;
        }

        /* Hero */
        .hero-section {
            background: var(--gradient-hero);
            padding: 3.5rem 2.5rem;
            border-radius: 24px;
            margin-bottom: 2.5rem;
            box-shadow: var(--shadow-card);
            position: relative;
            overflow: hidden;
            border: 1px solid rgba(255,255,255,0.1);
        }

        .hero-section::before {
            content: '';
            position: absolute;
            top: -50%; left: -50%;
            width: 200%; height: 200%;
            background: repeating-linear-gradient(
                45deg, transparent, transparent 10px,
                rgba(255,255,255,0.03) 10px, rgba(255,255,255,0.03) 20px
            );
            animation: shimmer 20s linear infinite;
        }

        @keyframes shimmer {
            0%   { transform: translateX(-50%) translateY(-50%) rotate(0deg); }
            100% { transform: translateX(-50%) translateY(-50%) rotate(360deg); }
        }

        .hero-content { position: relative; z-index: 1; }

        .hero-title {
            color: white;
            font-size: 3rem;
            font-weight: 800;
            margin: 0 0 0.75rem 0;
            letter-spacing: -1px;
            text-shadow: 0 4px 12px rgba(0,0,0,0.3);
            background: linear-gradient(to right, #ffffff, #f0f9ff);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }

        .hero-subtitle {
            color: rgba(255,255,255,0.95);
            font-size: 1.15rem;
            font-weight: 400;
            margin: 0;
            line-height: 1.7;
            text-shadow: 0 2px 8px rgba(0,0,0,0.2);
        }

        /* Section Titles */
        .section-title {
            color: var(--text-primary);
            font-size: 1.45rem;
            font-weight: 800;
            margin: 1.5rem 0 1rem 0;
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }

        .section-title::before {
            content: '';
            width: 5px;
            height: 28px;
            background: var(--gradient-purple);
            border-radius: 3px;
            box-shadow: var(--shadow-glow);
            flex-shrink: 0;
        }

        /* Sidebar */
        [data-testid="stSidebar"] {
            background: var(--bg-secondary);
            border-right: 1px solid rgba(255,255,255,0.05);
        }

        [data-testid="stSidebar"] * { color: var(--text-primary) !important; }

        .sidebar-title {
            background: var(--gradient-hero);
            color: white;
            padding: 2rem 1.25rem;
            margin: -1rem -1rem 1.5rem -1rem;
            border-radius: 0;
            text-align: center;
            box-shadow: var(--shadow-glow);
            position: relative;
            overflow: hidden;
        }

        .sidebar-title::before {
            content: '';
            position: absolute;
            top: 0; left: 0; right: 0; bottom: 0;
            background: linear-gradient(45deg, transparent 30%, rgba(255,255,255,0.1) 50%, transparent 70%);
            animation: shine 3s infinite;
        }

        @keyframes shine {
            0%, 100% { transform: translateX(-100%); }
            50%       { transform: translateX(100%); }
        }

        .sidebar-title h2 {
            margin: 0;
            font-size: 1.4rem;
            font-weight: 800;
            color: white;
            position: relative;
            z-index: 1;
            text-shadow: 0 2px 8px rgba(0,0,0,0.3);
        }

        .sidebar-title p {
            margin: 0.5rem 0 0 0;
            font-size: 0.85rem;
            opacity: 0.95;
            color: rgba(255,255,255,0.95);
            position: relative;
            z-index: 1;
        }

        .sidebar-stat {
            background: var(--card-bg);
            border-radius: 16px;
            padding: 1.25rem;
            margin: 0.75rem 0;
            box-shadow: var(--shadow-card);
            border: 1px solid rgba(255,255,255,0.05);
            transition: all 0.3s ease;
        }

        .sidebar-stat:hover {
            transform: translateX(4px);
            border-color: rgba(192,132,252,0.3);
        }

        /* Inputs */
        .stTextInput > div > div > input,
        .stSelectbox > div > div {
            background: var(--bg-secondary) !important;
            border: 1px solid rgba(255,255,255,0.1) !important;
            border-radius: 12px !important;
            color: var(--text-primary) !important;
        }

        input::placeholder { color: rgba(255,255,255,0.4) !important; }

        /* Buttons */
        .stButton > button {
            border-radius: 12px;
            font-weight: 700;
            background: var(--gradient-purple);
            color: white !important;
            border: none;
            padding: 0.65rem 1.75rem;
            transition: all 0.3s ease;
            box-shadow: var(--shadow-card);
        }

        .stButton > button:hover {
            transform: translateY(-3px);
            box-shadow: var(--shadow-glow);
        }

        /* Metrics */
        [data-testid="stMetricValue"] { color: var(--text-primary) !important; }
        [data-testid="stMetricLabel"] { color: var(--text-secondary) !important; }

        /* Alerts */
        .stAlert {
            border-radius: 16px;
            background: var(--card-bg) !important;
            border: 1px solid rgba(255,255,255,0.05);
        }

        /* Hide top bar */
        header[data-testid="stHeader"] { background: transparent !important; }

        /* Caption */
        .stCaption { color: var(--text-muted) !important; }

        /* Headings */
        h1, h2, h3, h4, h5, h6 { color: var(--text-primary) !important; }
        p, span, div { color: var(--text-secondary); }
    </style>
""", unsafe_allow_html=True)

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

# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
        <div class="sidebar-title">
            <h2>⚖️ Score Justification</h2>
            <p>RAG-powered dimension analysis</p>
        </div>
    """, unsafe_allow_html=True)

    st.markdown("""
        <div class="sidebar-stat">
            <div style="font-size:0.8rem;color:#94a3b8;font-weight:600;text-transform:uppercase;
                        letter-spacing:0.5px;margin-bottom:0.5rem;">About</div>
            <div style="font-size:0.85rem;color:#cbd5e1;line-height:1.6;">
                Enter a ticker and dimension to retrieve RAG-powered evidence explaining
                why a company received its AI-readiness score.
            </div>
        </div>
    """, unsafe_allow_html=True)

    st.markdown("""
        <div class="sidebar-stat">
            <div style="font-size:0.8rem;color:#94a3b8;font-weight:600;text-transform:uppercase;
                        letter-spacing:0.5px;margin-bottom:0.5rem;">Dimensions</div>
            <div style="font-size:0.85rem;color:#cbd5e1;line-height:1.8;">
                🗄 Data Infrastructure<br>
                ⚖ AI Governance<br>
                💻 Technology Stack<br>
                👥 Talent<br>
                🎯 Leadership<br>
                📦 Use Case Portfolio<br>
                🌱 Culture
            </div>
        </div>
    """, unsafe_allow_html=True)

# ── Hero Header ────────────────────────────────────────────────────────────────
st.markdown("""
    <div class="hero-section">
        <div class="hero-content">
            <div class="hero-title">Score Justification</div>
            <div class="hero-subtitle">RAG-powered explanation of why a company received a specific dimension score</div>
        </div>
    </div>
""", unsafe_allow_html=True)

# ── Controls ───────────────────────────────────────────────────────────────────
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

# ── Fetch ──────────────────────────────────────────────────────────────────────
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
            if event_type == 'progress':
                progress_placeholder.info(f"{event_data.get('message', '')}")
            elif event_type == 'token':
                full_summary += event_data.get('token', '')
                summary_placeholder.markdown(full_summary)
            elif event_type == 'complete':
                final_data['summary'] = event_data.get('summary', full_summary)
                final_data['cited_evidence'] = event_data.get('cited_evidence', [])
                final_data['gaps'] = event_data.get('gaps', [])
                final_data['evidence_strength'] = event_data.get('evidence_strength', 'moderate')
                progress_placeholder.success("Justification complete!")
            elif event_type == 'error':
                st.error(f"❌ Error: {event_data.get('error', 'Unknown error')}")
                st.stop()

        progress_placeholder.empty()
        data = final_data

    else:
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

# ── Score + gap ────────────────────────────────────────────────────────────────
st.divider()
col_score, col_gap = st.columns([1, 2])
with col_score:
    st.metric(label=DIM_KEY_TO_LABEL.get(j.get("dimension", dimension), dimension), value=score)
    st.progress(int(score) / 100)
with col_gap:
    st.markdown('<div class="section-title">Gap to Next Level</div>', unsafe_allow_html=True)
    gaps = j.get("gaps", [])
    if gaps:
        for g in gaps:
            st.warning(g)
    else:
        st.warning(j.get("gap_to_next_level", "No gap data available."))

# ── Evidence strength ──────────────────────────────────────────────────────────
if j.get("evidence_strength"):
    st.info(f"**Evidence Strength:** {j['evidence_strength']}")

# ── Rubric match ───────────────────────────────────────────────────────────────
rubric = j.get("rubric_match")
if rubric:
    st.divider()
    st.markdown('<div class="section-title">Rubric Criteria Match</div>', unsafe_allow_html=True)
    col_met, col_miss = st.columns(2)
    with col_met:
        st.markdown("**Criteria Met**")
        for c in rubric.get("current_criteria", []):
            st.success(c)
    with col_miss:
        st.markdown("**Criteria Missing**")
        for c in rubric.get("missing_criteria", []):
            st.error(c)

# ── Cited evidence ─────────────────────────────────────────────────────────────
st.divider()
evidence = j.get("cited_evidence", [])
st.markdown(f'<div class="section-title">Cited Evidence ({len(evidence)} sources)</div>', unsafe_allow_html=True)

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
