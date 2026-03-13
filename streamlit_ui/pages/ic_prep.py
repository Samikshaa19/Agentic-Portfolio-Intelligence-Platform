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

st.set_page_config(page_title="IC Prep | Org-AI-R", page_icon="📋", layout="wide")

api = APIClient()

REC_ICON  = {"Strong Buy": "🟢", "Buy": "🔵", "Hold": "🟡", "Sell": "🔴",
             "PROCEED": "🟢", "PROCEED WITH CAUTION": "🟡", "FURTHER DILIGENCE": "🔴"}
REC_COLOR = {"Strong Buy": "success", "Buy": "info", "Hold": "warning", "Sell": "error",
             "PROCEED": "success", "PROCEED WITH CAUTION": "warning", "FURTHER DILIGENCE": "error"}

DIM_ICONS = {
    "data_infrastructure": "🗄", "ai_governance": "⚖", "technology_stack": "💻",
    "talent": "👥", "leadership": "🎯", "use_case_portfolio": "📦", "culture": "🌱",
}


def score_color(score: float) -> str:
    lvl = get_level(score)
    return lvl.color


st.title("IC Meeting Prep")
st.caption("Full Investment Committee package — justification across all 7 AI-readiness dimensions.")

# ── Compact input card ────────────────────────────────────────────────────────
st.markdown(
    '<div style="background:var(--color-background-secondary);'
    'border:0.5px solid var(--color-border-tertiary);'
    'border-radius:12px;padding:16px 20px;margin-bottom:8px;">',
    unsafe_allow_html=True,
)

col_ticker, col_dim, col_btn = st.columns([1, 2, 1])
with col_ticker:
    st.markdown('<p style="font-size:12px;color:var(--color-text-secondary);margin:0 0 4px;">Ticker</p>', unsafe_allow_html=True)
    ticker = st.text_input(
        "ticker_input", placeholder="e.g. NVDA",
        label_visibility="collapsed", max_chars=10,
    ).upper().strip()

with col_dim:
    st.markdown('<p style="font-size:12px;color:var(--color-text-secondary);margin:0 0 4px;">Dimensions <span style="opacity:0.5">(optional — default: all 7)</span></p>', unsafe_allow_html=True)
    dim_selection = st.multiselect(
        "dim_input",
        options=DIM_KEYS,
        format_func=lambda k: f"{DIM_ICONS.get(k,'')} {DIM_KEY_TO_LABEL[k]}",
        placeholder="All dimensions",
        label_visibility="collapsed",
    )

with col_btn:
    st.markdown('<p style="font-size:12px;color:transparent;margin:0 0 4px;">.</p>', unsafe_allow_html=True)
    prepare = st.button("▶ Prepare", type="primary", use_container_width=True)

st.markdown('</div>', unsafe_allow_html=True)

if not ticker:
    st.info("Enter a ticker symbol and click **Prepare IC Package**.")
    st.stop()

# ── Fetch ─────────────────────────────────────────────────────────────────────
cache_key = f"ic_prep_{ticker}_{'_'.join(dim_selection)}"
if prepare or cache_key not in st.session_state:

    # Validate ticker exists before hitting the heavy endpoint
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

# ── Headline ──────────────────────────────────────────────────────────────────
st.divider()
rec        = pkg.get("recommendation", "—")
rec_icon   = REC_ICON.get(rec, "⚪")
org_score  = pkg.get("overall_score", pkg.get("org_air_score", 0))
lvl        = get_level(org_score)

# Score cards row
c1, c2, c3, c4 = st.columns(4)
c1.metric("Org-AI-R Score", f"{org_score:.1f}",    lvl.label)
c2.metric("VR Score",       f"{org_air.get('vr_score', 0):.1f}")
c3.metric("HR Score",       f"{org_air.get('hr_score', 0):.1f}")
c4.metric("Confidence",     f"{org_air.get('confidence', 0)*100:.1f}%")

# Recommendation banner
rec_fn = REC_COLOR.get(rec, "info")
getattr(st, rec_fn)(f"{rec_icon} **IC Recommendation: {rec}**")

# CI + evidence
ci_lo = org_air.get("ci_lower", 0)
ci_hi = org_air.get("ci_upper", 0)
if ci_lo and ci_hi:
    st.caption(
        f"95% CI: [{ci_lo:.2f}, {ci_hi:.2f}] · "
        f"Evidence: {org_air.get('evidence_count', pkg.get('evidence_count', 0))} signals · "
        f"Assessment date: {pkg.get('assessment_date', org_air.get('assessment_date', '—'))}"
    )

# ── Executive Summary ─────────────────────────────────────────────────────────
exec_summary = pkg.get("executive_summary", "")
if exec_summary:
    st.divider()
    st.subheader("Executive Summary")
    st.markdown(exec_summary)

# ── Strengths / Risks ─────────────────────────────────────────────────────────
st.divider()
strengths = pkg.get("strengths", pkg.get("key_strengths", []))
risks     = pkg.get("risks",     pkg.get("key_risks",     []))

col_s, col_r = st.columns(2)
with col_s:
    st.subheader("Key Strengths")
    if strengths:
        for s in strengths:
            st.success(s)
    else:
        st.caption("No strengths data returned.")
with col_r:
    st.subheader("Key Risks")
    if risks:
        for r in risks:
            st.error(r)
    else:
        st.caption("No risks data returned.")

# ── Dimension score overview bar chart ───────────────────────────────────────
dimensions = pkg.get("dimensions", [])
if dimensions:
    st.divider()
    st.subheader("Dimension Overview")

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

    # Visual score grid
    cols = st.columns(len(dim_items))
    for col, dim in zip(cols, dim_items):
        score = float(dim.get("score", 0))
        lvl_d = get_level(score)
        icon  = DIM_ICONS.get(dim.get("key", ""), "📄")
        label = dim.get("label", DIM_KEY_TO_LABEL.get(dim.get("key", ""), ""))
        with col:
            st.markdown(
                f'<div style="text-align:center;padding:12px 6px;'
                f'background:var(--color-background-secondary);'
                f'border-radius:8px;border-top:3px solid {lvl_d.color};">'
                f'<div style="font-size:16px;">{icon}</div>'
                f'<div style="font-size:11px;color:var(--color-text-secondary);'
                f'margin:4px 0;line-height:1.3">{label}</div>'
                f'<div style="font-size:20px;font-weight:500;color:{lvl_d.color}">'
                f'{score:.0f}</div>'
                f'<div style="font-size:10px;color:var(--color-text-secondary)">'
                f'{lvl_d.label}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    # ── Per-dimension deep dives ──────────────────────────────────────────────
    st.divider()
    st.subheader(" Dimension Deep-Dives")

    for dim in dim_items:
        score = float(dim.get("score", 0))
        lvl_d = get_level(score)
        key   = dim.get("key", "")
        label = dim.get("label", DIM_KEY_TO_LABEL.get(key, key))
        icon  = DIM_ICONS.get(key, "📄")
        header = f"{icon} {label} — {score:.1f} ({lvl_d.label})"

        with st.expander(header, expanded=False):
            col_prog, col_meta = st.columns([3, 1])
            with col_prog:
                st.progress(int(score) / 100)
            with col_meta:
                st.markdown(
                    f'<div style="text-align:right;color:{lvl_d.color};'
                    f'font-weight:500;font-size:22px;">{score:.0f}</div>',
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
                        f" {ev.get('source', ev.get('doc_id', '—'))} · "
                        f"{round(conf * 100)}% relevance"
                    )