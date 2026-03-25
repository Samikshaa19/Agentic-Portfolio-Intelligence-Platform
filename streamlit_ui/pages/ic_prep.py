"""
pages/ic_prep.py — IC Meeting Prep Package
"""

import sys
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient
from streamlit_ui.utils.shared import (
    DIM_KEYS, DIM_KEY_TO_LABEL,
    get_level, level_badge,
)

st.set_page_config(
    page_title="IC Meeting Prep | Org-AI-R",
    page_icon="📋",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Exact home.py CSS ──────────────────────────────────────────────────────────
st.markdown("""
    <style>
        :root {
            --bg-primary: #0f172a;
            --bg-secondary: #1e293b;
            --bg-tertiary: #334155;
            --card-bg: #1e293b;
            --card-hover: #334155;
            --gradient-purple: linear-gradient(135deg, #c084fc 0%, #8b5cf6 100%);
            --gradient-pink: linear-gradient(135deg, #ec4899 0%, #be185d 100%);
            --gradient-cyan: linear-gradient(135deg, #06b6d4 0%, #0891b2 100%);
            --gradient-emerald: linear-gradient(135deg, #10b981 0%, #059669 100%);
            --gradient-hero: linear-gradient(135deg, #8b5cf6 0%, #ec4899 50%, #06b6d4 100%);
            --text-primary: #f1f5f9;
            --text-secondary: #cbd5e1;
            --text-muted: #94a3b8;
            --accent-purple: #c084fc;
            --accent-pink: #ec4899;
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

        .stApp header { background: transparent !important; }
        header[data-testid="stHeader"] { background: transparent !important; }

        /* Hero */
        .hero-section {
            background: var(--gradient-hero);
            padding: 3.5rem 2.5rem;
            border-radius: 24px;
            margin-bottom: 2.5rem;
            box-shadow: var(--shadow-card);
            position: relative;
            overflow: hidden;
            border: 1px solid rgba(255, 255, 255, 0.1);
        }
        .hero-section::before {
            content: '';
            position: absolute; top: -50%; left: -50%;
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
            color: white; font-size: 3rem; font-weight: 800;
            margin: 0 0 0.75rem 0; letter-spacing: -1px;
            text-shadow: 0 4px 12px rgba(0,0,0,0.3);
            background: linear-gradient(to right, #ffffff, #f0f9ff);
            -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text;
        }
        .hero-subtitle {
            color: rgba(255,255,255,0.95); font-size: 1.15rem; font-weight: 400;
            margin: 0; line-height: 1.7; text-shadow: 0 2px 8px rgba(0,0,0,0.2);
        }

        /* Section titles */
        .section-title {
            color: var(--text-primary); font-size: 1.85rem; font-weight: 800;
            margin: 3rem 0 1.5rem 0; display: flex; align-items: center; gap: 0.75rem;
        }
        .section-title::before {
            content: ''; width: 5px; height: 32px;
            background: var(--gradient-purple); border-radius: 3px; box-shadow: var(--shadow-glow);
        }

        /* Modern cards */
        .modern-card {
            background: var(--card-bg); border-radius: 20px; padding: 1.75rem;
            box-shadow: var(--shadow-card); transition: all 0.3s cubic-bezier(0.4,0,0.2,1);
            border: 1px solid rgba(255,255,255,0.05); backdrop-filter: blur(10px); height: 100%;
        }
        .modern-card:hover {
            transform: translateY(-4px); box-shadow: var(--shadow-card-hover);
            border-color: rgba(192,132,252,0.3);
        }

        /* Metric cards */
        .metric-card {
            background: var(--gradient-purple); border-radius: 20px; padding: 2rem 1.75rem;
            box-shadow: var(--shadow-card); transition: all 0.4s cubic-bezier(0.4,0,0.2,1);
            border: 1px solid rgba(255,255,255,0.1); color: white;
            position: relative; overflow: hidden; height: 100%;
            display: flex; flex-direction: column; justify-content: center;
        }
        .metric-card:hover { transform: translateY(-6px) scale(1.02); box-shadow: var(--shadow-glow); }
        .metric-label {
            font-size: 0.85rem; font-weight: 600; opacity: 0.95;
            text-transform: uppercase; letter-spacing: 1px; margin-bottom: 0.75rem; position: relative; z-index: 1;
        }
        .metric-value {
            font-size: 2.5rem; font-weight: 800; margin: 0;
            position: relative; z-index: 1; text-shadow: 0 2px 8px rgba(0,0,0,0.2);
        }
        .metric-delta {
            font-size: 0.8rem; margin-top: 0.4rem; opacity: 0.85;
            position: relative; z-index: 1;
        }

        /* Dim score tile */
        .dim-tile {
            background: var(--card-bg); border-radius: 16px; padding: 1rem 0.75rem;
            text-align: center; border: 1px solid rgba(255,255,255,0.05);
            box-shadow: var(--shadow-card); transition: all 0.3s ease;
        }
        .dim-tile:hover { transform: translateY(-4px); border-color: rgba(192,132,252,0.3); }
        .dim-tile .dt-label { font-size: 11px; color: var(--text-muted); margin: 4px 0; line-height: 1.3; }
        .dim-tile .dt-score { font-size: 22px; font-weight: 700; }
        .dim-tile .dt-level { font-size: 10px; color: var(--text-muted); margin-top: 2px; }

        /* Sidebar */
        [data-testid="stSidebar"] {
            background: var(--bg-secondary);
            border-right: 1px solid rgba(255,255,255,0.05);
        }
        [data-testid="stSidebar"] .element-container { padding: 0.5rem 1rem; }
        section[data-testid="stSidebar"] * { color: white !important; }

        .sidebar-title {
            background: var(--gradient-hero); color: white;
            padding: 2rem 1.25rem; margin: -1rem -1rem 1.5rem -1rem;
            border-radius: 0; text-align: center; box-shadow: var(--shadow-glow);
            position: relative; overflow: hidden;
        }
        .sidebar-title::before {
            content: ''; position: absolute; top: 0; left: 0; right: 0; bottom: 0;
            background: linear-gradient(45deg, transparent 30%, rgba(255,255,255,0.1) 50%, transparent 70%);
            animation: shine 3s infinite;
        }
        @keyframes shine {
            0%,100% { transform: translateX(-100%); }
            50%      { transform: translateX(100%); }
        }
        .sidebar-title h2 {
            margin: 0; font-size: 1.4rem; font-weight: 800; color: white !important;
            position: relative; z-index: 1; text-shadow: 0 2px 8px rgba(0,0,0,0.3);
        }
        .sidebar-title p {
            margin: 0.5rem 0 0 0; font-size: 0.85rem; opacity: 0.95;
            color: rgba(255,255,255,0.95) !important; position: relative; z-index: 1;
        }

        .sidebar-stat {
            background: var(--card-bg); border-radius: 16px; padding: 1.25rem;
            margin: 0.75rem 0; box-shadow: var(--shadow-card);
            border: 1px solid rgba(255,255,255,0.05); transition: all 0.3s ease;
        }
        .sidebar-stat:hover { transform: translateX(4px); border-color: rgba(192,132,252,0.3); }

        /* Text */
        h1, h2, h3, h4, h5, h6 { color: var(--text-primary) !important; }
        p, span, div { color: var(--text-secondary); }
        strong { color: var(--text-primary); }

        /* Inputs */
        input::placeholder { color: rgba(255,255,255,0.4) !important; }
        input { color: white !important; }
        .stTextInput > div > div > input {
            background-color: var(--bg-tertiary) !important;
            border: 1px solid rgba(255,255,255,0.1) !important;
            border-radius: 12px !important; color: white !important;
        }
        .stSelectbox > div > div > div {
            background-color: var(--bg-tertiary) !important;
            border: 1px solid rgba(255,255,255,0.1) !important;
            border-radius: 12px !important; color: white !important;
        }

        /* Buttons */
        .stButton > button {
            border-radius: 12px; font-weight: 700;
            background: var(--gradient-purple); color: white; border: none;
            padding: 0.65rem 1.75rem; transition: all 0.3s ease; box-shadow: var(--shadow-card);
        }
        .stButton > button:hover { transform: translateY(-3px); box-shadow: var(--shadow-glow); }

        /* Metrics */
        [data-testid="stMetricValue"] { color: var(--text-primary) !important; }
        [data-testid="stMetricLabel"] { color: var(--text-secondary) !important; }

        /* Alerts */
        .stAlert {
            border-radius: 16px; box-shadow: var(--shadow-card);
            background: var(--card-bg) !important;
            border: 1px solid rgba(255,255,255,0.05) !important;
        }

        /* Tabs */
        .stTabs [data-baseweb="tab-list"] {
            background: var(--bg-secondary) !important;
            border-radius: 16px; padding: 0.5rem;
            border: 1px solid rgba(255,255,255,0.05);
        }
        .stTabs [data-baseweb="tab"] { color: var(--text-muted) !important; border-radius: 10px; }
        .stTabs [aria-selected="true"] {
            background: var(--gradient-purple) !important; color: white !important;
        }

        hr { border: none; height: 1px; background: rgba(255,255,255,0.06); margin: 2rem 0; }

        .stCaption { color: var(--text-muted) !important; }
        code {
            background: var(--bg-tertiary) !important; color: var(--accent-cyan) !important;
            padding: 0.2rem 0.5rem; border-radius: 6px; font-size: 0.9em;
            border: 1px solid rgba(6,182,212,0.2);
        }
    </style>
""", unsafe_allow_html=True)

# ── Constants ──────────────────────────────────────────────────────────────────
api = APIClient()

REC_ICON  = {"Strong Buy": "🟢", "Buy": "🔵", "Hold": "🟡", "Sell": "🔴",
             "PROCEED": "🟢", "PROCEED WITH CAUTION": "🟡", "FURTHER DILIGENCE": "🔴"}
REC_COLOR = {"Strong Buy": "success", "Buy": "info", "Hold": "warning", "Sell": "error",
             "PROCEED": "success", "PROCEED WITH CAUTION": "warning", "FURTHER DILIGENCE": "error"}

def score_color(score: float) -> str:
    return get_level(score).color

# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
        <div class="sidebar-title">
            <h2>📋 IC Meeting Prep</h2>
            <p>Investment Committee Package</p>
        </div>
    """, unsafe_allow_html=True)

    st.markdown("""
        <div class="sidebar-stat">
            <div style="font-size:0.75rem;color:var(--text-muted);text-transform:uppercase;
                        letter-spacing:0.5px;font-weight:600;margin-bottom:0.5rem;">About</div>
            <div style="font-size:0.9rem;color:var(--text-secondary);line-height:1.6;">
                Generates a full IC package with scores, executive summary, key risks &
                strengths, and per-dimension justifications.
            </div>
        </div>
    """, unsafe_allow_html=True)

    st.markdown("""
        <div class="sidebar-stat">
            <div style="font-size:0.75rem;color:var(--text-muted);text-transform:uppercase;
                        letter-spacing:0.5px;font-weight:600;margin-bottom:0.5rem;">💡 Tips</div>
            <div style="font-size:0.85rem;color:var(--text-secondary);line-height:1.6;">
                • Run evidence collection first for best results<br>
                • Leave dimensions blank to include all 7<br>
                • Results are cached for 5 minutes
            </div>
        </div>
    """, unsafe_allow_html=True)

# ── Hero ───────────────────────────────────────────────────────────────────────
st.markdown("""
    <div class="hero-section">
        <div class="hero-content">
            <h1 class="hero-title">📋 IC Meeting Prep</h1>
            <p class="hero-subtitle">
                Full Investment Committee package — scores, executive summary, key risks &amp; strengths,
                and justification across all 7 AI-readiness dimensions.
            </p>
        </div>
    </div>
""", unsafe_allow_html=True)

# ── Input card ─────────────────────────────────────────────────────────────────
with st.container(border=True):
    col_ticker, col_dim, col_btn = st.columns([1, 2, 1])
    with col_ticker:
        st.caption("Ticker Symbol")
        ticker = st.text_input(
            "ticker_input", placeholder="e.g. NVDA",
            label_visibility="collapsed", max_chars=10,
        ).upper().strip()
    with col_dim:
        st.caption("Dimensions — optional, leave blank for all 7")
        dim_selection = st.multiselect(
            "dim_input",
            options=DIM_KEYS,
            format_func=lambda k: DIM_KEY_TO_LABEL[k],
            placeholder="All 7 dimensions",
            label_visibility="collapsed",
        )
    with col_btn:
        st.markdown("<div style='padding-top:28px'/>", unsafe_allow_html=True)
        prepare = st.button("▶ Prepare Package", type="primary", use_container_width=True)

if not ticker:
    st.info("Enter a ticker symbol above and click **Prepare Package** to generate the IC report.")
    st.stop()

# ── Fetch ──────────────────────────────────────────────────────────────────────
cache_key = f"ic_prep_{ticker}_{'_'.join(dim_selection)}"
if prepare or cache_key not in st.session_state:

    with st.spinner(f"Looking up {ticker}…"):
        company = api.get_company_by_ticker(ticker)

    if not company:
        st.error(
            f"**Company '{ticker}' not found in the database.** "
            f"Please check the ticker symbol and try again, or add the company via Data Management.",
            icon="🔍",
        )
        st.stop()

    with st.spinner("Running justification across dimensions — this may take 30–60 s…"):
        try:
            data = api.get_ic_prep(
                ticker=ticker,
                dimensions=dim_selection if dim_selection else None,
            )
        except Exception as e:
            err = str(e)
            if "not found" in err.lower() or "404" in err:
                st.error(f"**Company '{ticker}' could not be found by the RAG pipeline.** "
                         f"Ensure signals have been collected first.", icon="⚠")
            elif "500" in err:
                st.error("**The IC prep pipeline encountered an internal error.** "
                         "Check that the RAG pipeline and ChromaDB are running.", icon="🔧")
            elif "timeout" in err.lower():
                st.error("**Request timed out.** The pipeline may be overloaded — try again in a moment.", icon="⏱")
            else:
                st.error(f"**Unexpected error:** {err}")
            st.stop()

    if not data:
        st.warning(
            f"**No IC package was returned for '{ticker}'.** "
            "This usually means no evidence has been indexed yet. "
            "Run the evidence collection pipeline first.",
            icon="📭",
        )
        st.stop()

    st.session_state[cache_key] = data

pkg = st.session_state[cache_key]

# Fetch VR/HR from org-air (ic-prep doesn't return them)
@st.cache_data(ttl=300)
def get_scores(t):
    c = api.get_company_by_ticker(t)
    if c:
        return api.get_org_air_score(c["id"]) or {}
    return {}

org_air = get_scores(ticker)

# ── Computed values ────────────────────────────────────────────────────────────
rec        = pkg.get("recommendation", "—")
rec_icon   = REC_ICON.get(rec, "⚪")
org_score  = pkg.get("overall_score", pkg.get("org_air_score", 0))
lvl        = get_level(org_score)
ci_lo      = org_air.get("ci_lower", 0)
ci_hi      = org_air.get("ci_upper", 0)

# ── Section: Scores ────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">Scores &amp; Recommendation</div>', unsafe_allow_html=True)

col1, col2, col3, col4 = st.columns(4, gap="medium")

with col1:
    st.markdown(f"""
        <div class="metric-card">
            <div class="metric-label">Org-AI-R Score</div>
            <div class="metric-value">{org_score:.1f}</div>
            <div class="metric-delta">{lvl.label}</div>
        </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown(f"""
        <div class="metric-card" style="background: var(--gradient-pink);">
            <div class="metric-label">VR Score</div>
            <div class="metric-value">{org_air.get('vr_score', 0):.1f}</div>
        </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown(f"""
        <div class="metric-card" style="background: var(--gradient-cyan);">
            <div class="metric-label">HR Score</div>
            <div class="metric-value">{org_air.get('hr_score', 0):.1f}</div>
        </div>
    """, unsafe_allow_html=True)

with col4:
    st.markdown(f"""
        <div class="metric-card" style="background: var(--gradient-emerald);">
            <div class="metric-label">Confidence</div>
            <div class="metric-value">{org_air.get('confidence', 0)*100:.1f}%</div>
        </div>
    """, unsafe_allow_html=True)

# Recommendation banner
st.markdown("<div style='margin-top:1.5rem'/>", unsafe_allow_html=True)
rec_fn = REC_COLOR.get(rec, "info")
getattr(st, rec_fn)(f"{rec_icon} **IC Recommendation: {rec}**")

if ci_lo and ci_hi:
    st.caption(
        f"95% CI: [{ci_lo:.2f}, {ci_hi:.2f}] · "
        f"Evidence: {org_air.get('evidence_count', pkg.get('evidence_count', 0))} signals · "
        f"Assessment date: {pkg.get('assessment_date', org_air.get('assessment_date', '—'))}"
    )

# ── Section: Executive Summary ─────────────────────────────────────────────────
exec_summary = pkg.get("executive_summary", "")
if exec_summary:
    st.markdown('<div class="section-title">Executive Summary</div>', unsafe_allow_html=True)
    st.markdown(f"""
        <div class="modern-card">
            <p style="color:var(--text-secondary);font-size:0.95rem;line-height:1.8;margin:0;">
                {exec_summary}
            </p>
        </div>
    """, unsafe_allow_html=True)

# ── Section: Strengths & Risks ─────────────────────────────────────────────────
strengths = pkg.get("strengths", pkg.get("key_strengths", []))
risks     = pkg.get("risks",     pkg.get("key_risks",     []))

st.markdown('<div class="section-title">Key Strengths &amp; Risks</div>', unsafe_allow_html=True)

col_s, col_r = st.columns(2, gap="medium")

with col_s:
    st.markdown("""
        <div class="modern-card" style="border-top: 4px solid #10b981;">
            <h4 style="color:#10b981;margin:0 0 1rem 0;font-size:1rem;font-weight:700;
                       display:flex;align-items:center;gap:0.5rem;">
                ✅ Key Strengths
            </h4>
        </div>
    """, unsafe_allow_html=True)
    if strengths:
        for s in strengths:
            st.success(s)
    else:
        st.caption("No strengths data returned.")

with col_r:
    st.markdown("""
        <div class="modern-card" style="border-top: 4px solid #ef4444;">
            <h4 style="color:#ef4444;margin:0 0 1rem 0;font-size:1rem;font-weight:700;
                       display:flex;align-items:center;gap:0.5rem;">
                ⚠️ Key Risks
            </h4>
        </div>
    """, unsafe_allow_html=True)
    if risks:
        for r in risks:
            st.error(r)
    else:
        st.caption("No risks data returned.")

# ── Section: Dimension Overview ────────────────────────────────────────────────
dimensions = pkg.get("dimensions", [])
if dimensions:
    st.markdown('<div class="section-title">Dimension Overview</div>', unsafe_allow_html=True)

    if isinstance(dimensions, dict):
        dim_items = [
            {"key": k,
             "label": DIM_KEY_TO_LABEL.get(k, k),
             "score": v if isinstance(v, (int, float)) else v.get("score", 0),
             "summary": "", "gap": ""}
            for k, v in dimensions.items()
        ]
    else:
        dim_items = dimensions

    # Score tile grid
    cols = st.columns(len(dim_items), gap="medium")
    for col, dim in zip(cols, dim_items):
        score = float(dim.get("score", 0))
        lvl_d = get_level(score)
        label = dim.get("label", DIM_KEY_TO_LABEL.get(dim.get("key", ""), ""))
        with col:
            st.markdown(
                f'<div class="dim-tile" style="border-top:3px solid {lvl_d.color};">'
                f'<div class="dt-label">{label}</div>'
                f'<div class="dt-score" style="color:{lvl_d.color};">{score:.0f}</div>'
                f'<div class="dt-level">{lvl_d.label}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    # ── Section: Dimension Deep-Dives ─────────────────────────────────────────
    st.markdown('<div class="section-title">Dimension Deep-Dives</div>', unsafe_allow_html=True)

    for dim in dim_items:
        score = float(dim.get("score", 0))
        lvl_d = get_level(score)
        key   = dim.get("key", "")
        label = dim.get("label", DIM_KEY_TO_LABEL.get(key, key))
        header = f"{label} — {score:.1f} ({lvl_d.label})"

        with st.expander(header, expanded=False):
            col_prog, col_meta = st.columns([3, 1])
            with col_prog:
                st.progress(int(score) / 100)
            with col_meta:
                st.markdown(
                    f'<div style="text-align:right;color:{lvl_d.color};'
                    f'font-weight:700;font-size:22px;">{score:.0f}</div>',
                    unsafe_allow_html=True,
                )

            if dim.get("summary"):
                st.markdown(dim["summary"])

            gaps = dim.get("gaps", [])
            if dim.get("gap"):
                gaps = [dim["gap"]] + gaps
            if gaps:
                st.markdown("**Gaps to next level:**")
                for g in gaps:
                    st.warning(g, icon="⚠")

            cited = dim.get("cited_evidence", [])
            if cited:
                st.markdown(f"**Evidence ({len(cited)} sources):**")
                for ev in cited[:3]:
                    conf = ev.get("relevance_score", ev.get("confidence", 0))
                    st.caption(
                        f"📄 {ev.get('source', ev.get('doc_id', '—'))} · "
                        f"{round(conf * 100)}% relevance"
                    )
