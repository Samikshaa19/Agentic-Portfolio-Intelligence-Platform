"""
pages/investment_search.py — Investment Search UI

Three tabs matching the two search endpoints:
  Tab 1: Investment Q&A     → GET /api/v1/search  (natural language, optional filters)
  Tab 2: IC Meeting Prep    → GET /api/v1/search/dimensions  (all 7 dims at once)
  Tab 3: Dimension Deep Dive → GET /api/v1/search  (filtered by dimension)

All tabs share a company selector at the top.
"""

import sys
from pathlib import Path
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from streamlit_ui.utils.api_client import APIClient
from streamlit_ui.utils.shared import (
    DIMENSIONS, DIM_KEYS, DIM_KEY_TO_LABEL,
    confidence_chip,
)

st.set_page_config(
    page_title="Investment Search | Org-AI-R",
    layout="wide",
)

# ── Home.py Dark Theme ─────────────────────────────────────────────────────────
st.markdown("""
    <style>
        /* Dark Theme Color Palette */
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

        /* Hero Section */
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

        /* Modern Card */
        .modern-card {
            background: var(--card-bg);
            border-radius: 20px;
            padding: 1.75rem;
            box-shadow: var(--shadow-card);
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            border: 1px solid rgba(255,255,255,0.05);
            backdrop-filter: blur(10px);
        }

        .modern-card:hover {
            transform: translateY(-4px);
            box-shadow: var(--shadow-card-hover);
            border-color: rgba(192,132,252,0.3);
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

        /* Inputs & selects */
        .stTextInput > div > div > input,
        .stSelectbox > div > div,
        .stNumberInput > div > div > input {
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

        /* Tabs */
        .stTabs [data-baseweb="tab-list"] {
            background: var(--bg-secondary);
            border-radius: 12px;
            padding: 4px;
            gap: 4px;
        }

        .stTabs [data-baseweb="tab"] {
            border-radius: 10px;
            color: var(--text-muted) !important;
            font-weight: 600;
            padding: 0.6rem 1.25rem;
        }

        .stTabs [aria-selected="true"] {
            background: var(--gradient-purple) !important;
            color: white !important;
        }

        /* Metric */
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

# ── Companies loader (module-level for stable cache) ──────────────────────────
@st.cache_data(ttl=300)
def load_companies():
    data = api.get_companies(page_size=100)
    if data and "items" in data:
        return {c["ticker"]: c for c in data["items"]}
    return {}

# ── Shared constants ───────────────────────────────────────────────────────────
SAMPLE_QUESTION_TEMPLATES = [
    "What are the main AI governance risks for {company}?",
    "How strong is {company}'s ML talent pipeline?",
    "Does {company} have a formal AI ethics board?",
    "What evidence supports {company}'s technology stack score?",
    "Show me {company}'s AI patent portfolio",
]

DIM_LABELS_MAP = {d["key"]: d["label"] for d in DIMENSIONS}
DIM_ICONS = {
    "data_infrastructure":  "🗄",
    "ai_governance":        "⚖",
    "technology_stack":     "💻",
    "talent":               "👥",
    "leadership":           "🎯",
    "use_case_portfolio":   "📦",
    "culture":              "🌱",
}


# ── Shared result renderer ─────────────────────────────────────────────────────
def _render_result(r: dict, show_dimension: bool = True) -> None:
    import re
    score       = r.get("score", 0)
    border      = "#22c55e" if score >= 0.0085 else "#eab308" if score >= 0.005 else "#ef4444"
    score_color = "#22c55e" if score >= 0.0085 else "#eab308" if score >= 0.005 else "#ef4444"
    dim_key     = r.get("dimension", "")
    dim_lbl     = DIM_KEY_TO_LABEL.get(dim_key, dim_key)
    source      = r.get("source_type", r.get("source", "—"))
    content     = r.get("content", "")

    sentences = re.split(r'(?<=[.!?])\s+', content)
    preview   = " ".join(sentences[:2])
    extra     = " ".join(sentences[2:])

    # Header row using columns — avoids nested HTML rendering issues
    col_src, col_dim, col_score = st.columns([2, 3, 1])
    with col_src:
        st.markdown(f"**{source}**")
    with col_dim:
        if show_dimension and dim_lbl:
            st.markdown(
                f'<span style="background:#6366f122;color:#a5b4fc;border:1px solid #6366f144;'
                f'border-radius:4px;padding:2px 8px;font-size:12px;">'
                f'{DIM_ICONS.get(dim_key,"📄")} {dim_lbl}</span>',
                unsafe_allow_html=True,
            )
    with col_score:
        st.markdown(
            f'<span style="color:{score_color};font-weight:700;">{score:.4f}</span>',
            unsafe_allow_html=True,
        )

    # Content card
    st.markdown(
        f'<div style="border-left:3px solid {border};padding:10px 16px;'
        f'margin-bottom:4px;background:#1e293b;border-radius:0 6px 6px 0;">'
        f'<div style="color:#cbd5e1;font-size:14px;line-height:1.6;">{preview}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if extra.strip():
        with st.expander("See more"):
            st.markdown(
                f'<div style="color:#cbd5e1;font-size:14px;line-height:1.8;">{extra}</div>',
                unsafe_allow_html=True,
            )
    st.markdown("")


# ── Sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
        <div class="sidebar-title">
            <h2>🔎 Investment Search</h2>
            <p>Evidence retrieval across all AI-readiness dimensions</p>
        </div>
    """, unsafe_allow_html=True)

    st.markdown("""
        <div class="sidebar-stat">
            <div style="font-size:0.8rem;color:#94a3b8;font-weight:600;text-transform:uppercase;
                        letter-spacing:0.5px;margin-bottom:0.5rem;">About</div>
            <div style="font-size:0.85rem;color:#cbd5e1;line-height:1.6;">
                Search evidence across 7 AI-readiness dimensions using natural language or structured queries.
            </div>
        </div>
    """, unsafe_allow_html=True)

    st.markdown("""
        <div class="sidebar-stat">
            <div style="font-size:0.8rem;color:#94a3b8;font-weight:600;text-transform:uppercase;
                        letter-spacing:0.5px;margin-bottom:0.5rem;">Tabs</div>
            <div style="font-size:0.85rem;color:#cbd5e1;line-height:1.8;">
                💬 <b>Investment Q&A</b> — Free-form questions<br>
                📋 <b>IC Meeting Prep</b> — All 7 dimensions at once<br>
                🔎 <b>Dimension Deep Dive</b> — Single dimension focus
            </div>
        </div>
    """, unsafe_allow_html=True)


# ── Hero Header ────────────────────────────────────────────────────────────────
st.markdown("""
    <div class="hero-section">
        <div class="hero-content">
            <div class="hero-title">Investment Search</div>
            <div class="hero-subtitle">Search investment evidence across portfolio companies</div>
        </div>
    </div>
""", unsafe_allow_html=True)


# ── Shared company selector ────────────────────────────────────────────────────
with st.container():
    col_company, col_info = st.columns([2, 3])
    with col_company:
        companies = load_companies()
        ticker_options = list(companies.keys()) if companies else []

        selected_ticker = st.selectbox(
            "Company",
            options=[""] + ticker_options,
            format_func=lambda t: "Select a company…" if t == "" else f"{t} — {companies[t]['name']}" if t in companies else t,
        )
        selected_company_id = companies[selected_ticker]["id"] if selected_ticker and selected_ticker in companies else ""

    with col_info:
        if selected_ticker and selected_company_id:
            st.info(f"**{companies[selected_ticker]['name']}** · ID: `{selected_company_id[:8]}…`", icon="🏢")
        else:
            st.warning("Select a company to enable search.")


# ── Tabs ───────────────────────────────────────────────────────────────────────
tab1, tab2, tab3 = st.tabs([
    "💬  Investment Q&A",
    "📋  IC Meeting Prep",
    "🔎  Dimension Deep Dive",
])


# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — Investment Q&A
# GET /api/v1/search  (natural language, optional dimension filter)
# ─────────────────────────────────────────────────────────────────────────────
with tab1:
    st.markdown('<div class="section-title">💬 Investment Q&A</div>', unsafe_allow_html=True)
    st.caption("Ask natural-language questions about company AI readiness scores.")

    # Sample question chips
    if selected_ticker and selected_ticker in companies:
        company_name = companies[selected_ticker]["name"]
        sample_questions = [q.format(company=company_name) for q in SAMPLE_QUESTION_TEMPLATES]

        st.markdown("**Try a sample question:**")
        sample_cols = st.columns(len(sample_questions))

        for i, (col, q) in enumerate(zip(sample_cols, sample_questions)):
            with col:
                if st.button(q, key=f"sample_{i}", use_container_width=True):
                    st.session_state.tab1_query = q
    else:
        st.caption("Select a company to see sample questions")

    # Query input
    query = st.text_input(
        "Your question",
        placeholder="e.g. Why did company score 72 on Data Infrastructure?",
        label_visibility="collapsed",
        key="tab1_query",
    )

    col_dim, col_topk, col_btn = st.columns([3, 1, 1])
    with col_dim:
        dim_filter = st.selectbox(
            "Filter by dimension (optional)",
            options=["All Dimensions"] + DIM_KEYS,
            format_func=lambda k: "All Dimensions" if k == "All Dimensions" else DIM_KEY_TO_LABEL[k],
        )
        dimension_param = "" if dim_filter == "All Dimensions" else dim_filter
    with col_topk:
        top_k = st.number_input("Results", min_value=1, max_value=10, value=2)
    with col_btn:
        st.markdown("<div style='padding-top:28px'/>", unsafe_allow_html=True)
        ask = st.button("Ask ▶", type="primary", use_container_width=True, disabled=not query)

    # Execute search
    cache_key = f"qa_{selected_company_id}_{query}_{dimension_param}_{top_k}"
    if ask and query:
        with st.spinner("Searching evidence…"):
            data = api.search_evidence(
                query=query,
                company_id=selected_company_id,
                dimension=dimension_param,
                top_k=top_k,
            )
        results = data.get("results", data) if isinstance(data, dict) else data or []
        st.session_state[cache_key] = results

    if cache_key in st.session_state:
        results = st.session_state[cache_key]
        st.markdown(f"**{len(results)} result(s)** for: *{query}*")

        if not results:
            st.info("No evidence found. Try a broader query or remove the dimension filter.")
        else:
            for r in results:
                _render_result(r)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 — IC Meeting Prep
# GET /api/v1/search/dimensions  (all 7 dimensions at once)
# ─────────────────────────────────────────────────────────────────────────────
with tab2:
    st.markdown('<div class="section-title">📋 IC Meeting Prep</div>', unsafe_allow_html=True)
    st.caption("One query — evidence retrieved across all 7 AI-readiness dimensions simultaneously.")

    col_q, col_k, col_btn2 = st.columns([4, 1, 1])
    with col_q:
        st.caption("Query")
        ic_query = st.text_input(
            "ic_query",
            placeholder="e.g. AI strategy and readiness for investment",
            label_visibility="collapsed",
        )
    with col_k:
        st.caption("Per dimension")
        ic_top_k = st.number_input("ic_top_k", min_value=1, max_value=10, value=2, label_visibility="collapsed")
    with col_btn2:
        st.markdown("<div style='padding-top:28px'/>", unsafe_allow_html=True)
        prep = st.button(
            "Prepare ▶",
            type="primary",
            use_container_width=True,
            disabled=not (ic_query and selected_company_id),
        )

    if not selected_company_id:
        st.warning("Select a company above to run IC Meeting Prep.")

    ic_cache = f"ic_{selected_company_id}_{ic_query}_{ic_top_k}"
    if prep and ic_query and selected_company_id:
        with st.spinner("Searching all 7 dimensions…"):
            ic_data = api.search_evidence_by_dimensions(
                query=ic_query,
                company_id=selected_company_id,
                top_k=ic_top_k,
            ) or {}
        st.session_state[ic_cache] = ic_data

    if ic_cache in st.session_state:
        ic_data = st.session_state[ic_cache]
        total   = sum(len(v) for v in ic_data.values())
        dims_with_results = sum(1 for v in ic_data.values() if v)
        st.markdown(f"**{total} evidence chunks** across **{dims_with_results}/7 dimensions**")

        # Summary bar
        summary_cols = st.columns(7)
        for col, dim in zip(summary_cols, DIMENSIONS):
            key   = dim["key"]
            count = len(ic_data.get(key, []))
            color = "#22c55e" if count >= 3 else "#eab308" if count >= 1 else "#ef4444"
            with col:
                st.markdown(
                    f'<div style="text-align:center;padding:8px;background:#1e293b;'
                    f'border-radius:6px;border-top:3px solid {color}">'
                    f'<div style="font-size:18px">{DIM_ICONS.get(key,"📄")}</div>'
                    f'<div style="font-size:11px;color:#94a3b8">{dim["label"]}</div>'
                    f'<div style="font-weight:700;color:{color}">{count}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

        st.divider()

        # Per-dimension accordions
        for dim in DIMENSIONS:
            key    = dim["key"]
            label  = dim["label"]
            chunks = ic_data.get(key, [])
            icon   = DIM_ICONS.get(key, "📄")
            header = f"{icon} {label} — **{len(chunks)} chunk(s)**"

            with st.expander(header, expanded=len(chunks) > 0):
                if not chunks:
                    st.caption("No evidence found for this dimension.")
                else:
                    for r in chunks:
                        _render_result(r, show_dimension=False)


# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 — Dimension Deep Dive
# GET /api/v1/search  filtered by dimension
# ─────────────────────────────────────────────────────────────────────────────
with tab3:
    st.markdown('<div class="section-title">🔎 Dimension Deep Dive</div>', unsafe_allow_html=True)
    st.caption("Focused search within a single dimension for detailed evidence analysis.")

    col_d, col_q3, col_k3, col_btn3 = st.columns([2, 3, 1, 1])
    with col_d:
        deep_dim = st.selectbox(
            "Dimension",
            options=DIM_KEYS,
            format_func=lambda k: f"{DIM_ICONS.get(k,'📄')} {DIM_KEY_TO_LABEL[k]}",
            key="deep_dim",
        )
    with col_q3:
        st.caption("Query")
        deep_query = st.text_input(
            "Query",
            placeholder=f"e.g. What evidence supports the {DIM_KEY_TO_LABEL.get(deep_dim, '')} score?",
            label_visibility="collapsed",
            key="deep_query",
        )
    with col_k3:
        st.caption("Results")
        deep_k = st.number_input("deep_k", min_value=1, max_value=50, value=5, label_visibility="collapsed", key="deep_k")
    with col_btn3:
        st.markdown("<div style='padding-top:28px'/>", unsafe_allow_html=True)
        dive = st.button("Search ▶", type="primary", use_container_width=True, disabled=not deep_query)

    deep_cache = f"deep_{selected_company_id}_{deep_dim}_{deep_query}_{deep_k}"
    if dive and deep_query:
        with st.spinner(f"Searching {DIM_KEY_TO_LABEL[deep_dim]} evidence…"):
            data = api.search_evidence(
                query=deep_query,
                company_id=selected_company_id,
                dimension=deep_dim,
                top_k=deep_k,
            )
        results = data.get("results", data) if isinstance(data, dict) else data or []
        st.session_state[deep_cache] = results

    if deep_cache in st.session_state:
        results = st.session_state[deep_cache]
        lvl_label = DIM_KEY_TO_LABEL.get(deep_dim, deep_dim)
        st.markdown(f"**{len(results)} result(s)** in **{lvl_label}**")
        st.divider()

        if not results:
            st.info("No evidence found. Try a broader query.")
        else:
            # Score distribution
            if results:
                scores = [r.get("score", 0) for r in results]
                avg    = sum(scores) / len(scores)
                col_a, col_b, col_c = st.columns(3)
                col_a.metric("Results Found",  len(results))
                col_b.metric("Avg RRF Score",  f"{avg:.4f}")
                col_c.metric("Top Score",      f"{max(scores):.4f}")
                st.divider()

            for r in results:
                _render_result(r, show_dimension=False)
