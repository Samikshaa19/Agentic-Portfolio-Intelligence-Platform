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
from streamlit_ui.utils.theme import apply_page_theme, page_header

st.set_page_config(
    page_title="Investment Search | Org-AI-R",
    layout="wide",
)

# Apply theme
apply_page_theme()

api = APIClient()

# ── Shared constants ──────────────────────────────────────────────────────────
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


# ── Shared result renderer ────────────────────────────────────────────────────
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

# ── Header ────────────────────────────────────────────────────────────────────
page_header("Investment Search", "Search investment evidence across portfolio companies")

# ── Shared company selector ───────────────────────────────────────────────────
with st.container():
    col_company, col_info = st.columns([2, 3])
    with col_company:
        # Load companies for dropdown
        @st.cache_data(ttl=300)
        def load_companies():
            data = api.get_companies(page_size=100)
            if data and "items" in data:
                return {c["ticker"]: c for c in data["items"]}
            return {}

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



# ── Tabs ──────────────────────────────────────────────────────────────────────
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
    st.subheader("Investment Q&A")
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
                    # Directly set the text_input's session state value
                    st.session_state.tab1_query = q
                    st.rerun()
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
    st.subheader("IC Meeting Prep")
    st.caption("One query — evidence retrieved across all 7 AI-readiness dimensions simultaneously.")

    col_q, col_k, col_btn2 = st.columns([4, 1, 1])
    with col_q:
        st.markdown('<p style="font-size:12px;color:var(--color-text-secondary);margin:0 0 4px;">Query</p>', unsafe_allow_html=True)
        ic_query = st.text_input(
            "ic_query",
            placeholder="e.g. AI strategy and readiness for investment",
            label_visibility="collapsed",
        )
    with col_k:
        st.markdown('<p style="font-size:12px;color:var(--color-text-secondary);margin:0 0 4px;">Per dimension</p>', unsafe_allow_html=True)
        ic_top_k = st.number_input("ic_top_k", min_value=1, max_value=10, value=2, label_visibility="collapsed")
    with col_btn2:
        st.markdown('<p style="font-size:12px;color:transparent;margin:0 0 4px;">.</p>', unsafe_allow_html=True)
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
    st.subheader("Dimension Deep Dive")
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
        st.markdown('<p style="font-size:12px;color:var(--color-text-secondary);margin:0 0 4px;">Query</p>', unsafe_allow_html=True)
        deep_query = st.text_input(
            "Query",
            placeholder=f"e.g. What evidence supports the {DIM_KEY_TO_LABEL.get(deep_dim, '')} score?",
            label_visibility="collapsed",
            key="deep_query",
        )
    with col_k3:
        st.markdown('<p style="font-size:12px;color:var(--color-text-secondary);margin:0 0 4px;">Results</p>', unsafe_allow_html=True)
        deep_k = st.number_input("deep_k", min_value=1, max_value=50, value=5, label_visibility="collapsed", key="deep_k")
    with col_btn3:
        st.markdown('<p style="font-size:12px;color:transparent;margin:0 0 4px;">.</p>', unsafe_allow_html=True)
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