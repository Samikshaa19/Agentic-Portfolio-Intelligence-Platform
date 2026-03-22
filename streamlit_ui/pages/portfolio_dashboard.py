"""
Task 9.6 — Portfolio Dashboard (lazy load)
Loads one company at a time instead of all 17 on startup.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import asyncio
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from streamlit_ui.utils.theme import apply_page_theme, page_header, section_header
from app.services.integration.portfolio_data_service import get_portfolio_data_service
from app.services.tracking.history_tracker import get_history_tracker
from dashboard.components.evidence_display import (render_company_evidence_panel,render_evidence_summary_table)
st.set_page_config(
    page_title="Portfolio Dashboard | Org-AI-R",
    page_icon="📊",
    layout="wide",
)
apply_page_theme()
page_header("Portfolio Dashboard", "Integrated CS1-CS4 view for IC meetings")

# ── Known tickers (from CS1 — avoids loading all companies just to get names) ─
KNOWN_TICKERS = [
    "AAPL", "NVDA", "MSFT", "AMZN", "NFLX",
    "JPM", "GS", "WMT", "TGT", "DG",
    "UNH", "HCA", "GE", "DE", "CAT",
    "ADP", "PAYX",
]

# ── Helpers ───────────────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def load_company(ticker: str):
    """Load a single company view from CS3 (cached per ticker, 5 min)."""
    svc = get_portfolio_data_service()
    return asyncio.run(svc.get_company_view(ticker))


def get_selected_ticker() -> str:
    return st.session_state.get("active_ticker", KNOWN_TICKERS[0])


@st.cache_data(ttl=300, show_spinner=False)
def load_history(company_id: str, limit: int = 20):
    async def _load():
        tracker = get_history_tracker()
        await tracker.initialize()
        return await tracker.get_company_history(company_id, limit)
    return asyncio.run(_load())


# ── View selector ─────────────────────────────────────────────────────────────

st.markdown("**Select View:**")
views = ["📊 Portfolio Overview", "🏢 Company Detail", "📈 Historical Trends"]
selected_view = st.radio("view", views, horizontal=True, label_visibility="collapsed")
st.divider()

# ── Company picker (sidebar) ──────────────────────────────────────────────────

st.sidebar.subheader("Quick Company Selector")
ticker = st.sidebar.selectbox("Select Company", KNOWN_TICKERS, key="ticker_select")
load_clicked = st.sidebar.button("🔍 Load Company", use_container_width=True)

# Store the confirmed ticker separately so the view only updates on button click
if load_clicked or "active_ticker" not in st.session_state:
    st.session_state["active_ticker"] = ticker
    st.cache_data.clear()

st.sidebar.divider()
st.sidebar.caption(f"**Currently loaded:** {st.session_state.get('active_ticker', 'None')}")
st.sidebar.caption("💡 Use Company Detail view to load individual company data")

# ── View 1: Portfolio Overview (lightweight — no per-company API calls) ───────

if selected_view == "📊 Portfolio Overview":
    section_header("📊 Portfolio Overview")
    st.info(
        "Portfolio overview loads all companies and is slow by design. "
        "Use **Company Detail** for a fast single-company view."
    )

    if st.button("Load Full Portfolio"):
        with st.spinner("Loading all companies from CS3..."):
            svc = get_portfolio_data_service()
            companies = asyncio.run(svc.get_portfolio_view("default"))

        if not companies:
            st.error("No companies loaded. Check CS3 is running.")
        else:
            fund_air = sum(c.org_air for c in companies) / len(companies)
            col1, col2, col3 = st.columns(3)
            col1.metric("Fund-AI-R", f"{fund_air:.1f}")
            col2.metric("Companies", len(companies))
            col3.metric("Total Evidence", sum(c.evidence_count for c in companies))

            data = [{
                "Ticker": c.ticker, "Name": c.name, "Sector": c.sector,
                "Org-AI-R": round(c.org_air, 1),
                "V^R": round(c.vr_score, 1), "H^R": round(c.hr_score, 1),
                "Δ Entry": round(c.delta_since_entry, 1),
                "Evidence": c.evidence_count,
            } for c in companies]
            df = pd.DataFrame(data).sort_values("Org-AI-R", ascending=False)
            st.dataframe(df, use_container_width=True, hide_index=True)

            st.divider()

            # VR vs HR scatter plot (spec requirement)
            section_header("V^R vs H^R Map")
            df_full = pd.DataFrame([{
                "Ticker":   c.ticker,
                "V^R":      round(c.vr_score, 1),
                "H^R":      round(c.hr_score, 1),
                "Org-AI-R": round(c.org_air, 1),
                "Sector":   c.sector,
            } for c in companies])

            fig = px.scatter(
                df_full,
                x="V^R",
                y="H^R",
                size="Org-AI-R",
                color="Sector",
                hover_name="Ticker",
                title="Portfolio AI-Readiness Map (V^R vs H^R)",
                labels={"V^R": "V^R (Idiosyncratic)", "H^R": "H^R (Systematic)"},
                range_x=[0, 100],
                range_y=[0, 100],
            )
            fig.add_hline(y=60, line_dash="dash", line_color="gray",
                          annotation_text="H^R Threshold")
            fig.add_vline(x=60, line_dash="dash", line_color="gray",
                          annotation_text="V^R Threshold")
            fig.update_layout(height=500)
            st.plotly_chart(fig, use_container_width=True)

# ── View 2: Company Detail (fast — one company at a time) ─────────────────────

elif selected_view == "🏢 Company Detail":
    section_header("🏢 Company Detail")

    # Company selector directly in the view
    st.info("💡 Select a company below to load data only for that company (faster than loading all companies)")

    col1, col2 = st.columns([3, 1])
    with col1:
        selected_ticker = st.selectbox(
            "Select Company to Load",
            KNOWN_TICKERS,
            index=KNOWN_TICKERS.index(get_selected_ticker()) if get_selected_ticker() in KNOWN_TICKERS else 0,
            key="company_detail_ticker"
        )
    with col2:
        st.write("")  # Spacing
        st.write("")  # Spacing
        if st.button("🔍 Load Data", type="primary", use_container_width=True):
            st.session_state["active_ticker"] = selected_ticker
            st.cache_data.clear()
            st.rerun()

    ticker = get_selected_ticker()

    st.divider()
    st.subheader(f"📊 {ticker}")

    with st.spinner(f"Loading {ticker}..."):
        co = load_company(ticker)

    if co is None:
        st.error(f"Could not load {ticker}. Check CS3 has an assessment for this company.")
        st.stop()

    # Metrics row
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Org-AI-R", f"{co.org_air:.1f}")
    col2.metric("Δ Entry", f"{co.delta_since_entry:+.1f}",
                delta=f"{co.delta_since_entry:+.1f}",
                delta_color="normal" if co.delta_since_entry >= 0 else "inverse")
    col3.metric("CI", f"[{co.confidence_interval[0]:.1f}, {co.confidence_interval[1]:.1f}]")
    col4.metric("Evidence", f"{co.evidence_count:,}")

    st.divider()

    # Score components
    section_header("Score Components")
    col1, col2, col3 = st.columns(3)
    col1.metric("V^R", f"{co.vr_score:.1f}")
    col2.metric("H^R", f"{co.hr_score:.1f}")
    col3.metric("Synergy", f"{co.synergy_score:.1f}")
    st.info(
        f"**Formula:** 0.88 × (0.60 × {co.vr_score:.1f} + 0.40 × {co.hr_score:.1f}) "
        f"+ 0.12 × {co.synergy_score:.1f} = **{co.org_air:.1f}**"
    )

    st.divider()

    # Dimension breakdown
    section_header("Dimensions")
    if co.dimension_scores:
        dims   = list(co.dimension_scores.keys())
        scores = list(co.dimension_scores.values())
        labels = [d.replace("_", " ").title() for d in dims]

        col_radar, col_bars = st.columns(2)

        with col_radar:
            fig = go.Figure()
            fig.add_trace(go.Scatterpolar(
                r=scores, theta=labels, fill="toself",
                line=dict(color="#3b82f6", width=2),
                fillcolor="rgba(59,130,246,0.2)",
            ))
            fig.update_layout(
                polar=dict(radialaxis=dict(range=[0, 100])),
                showlegend=False, title="Radar", height=400,
            )
            st.plotly_chart(fig, use_container_width=True)

        with col_bars:
            df = pd.DataFrame({"Dimension": labels, "Score": scores}).sort_values("Score")
            fig = px.bar(df, y="Dimension", x="Score", orientation="h",
                         color="Score", color_continuous_scale="RdYlGn", range_color=[0, 100])
            fig.update_layout(showlegend=False, title="Scores", height=400)
            st.plotly_chart(fig, use_container_width=True)
    else:
        st.warning("No dimension scores available.")
    st.divider()
    section_header("Evidence Summary")
    svc = get_portfolio_data_service()
    justifications = asyncio.run(svc.get_justification(ticker, dimension="all")) or {}
    if justifications:
        render_evidence_summary_table(justifications)
    else:
        st.info("No evidence justifications available for this company.")

# ── View 3: Historical Trends ─────────────────────────────────────────────────

elif selected_view == "📈 Historical Trends":
    section_header("📈 Historical Trends")

    # Company selector directly in the view
    st.info("💡 Select a company below to view its historical assessment trends")

    col1, col2 = st.columns([3, 1])
    with col1:
        selected_ticker = st.selectbox(
            "Select Company to View History",
            KNOWN_TICKERS,
            index=KNOWN_TICKERS.index(get_selected_ticker()) if get_selected_ticker() in KNOWN_TICKERS else 0,
            key="historical_trends_ticker"
        )
    with col2:
        st.write("")  # Spacing
        st.write("")  # Spacing
        if st.button("📊 Load History", type="primary", use_container_width=True):
            st.session_state["active_ticker"] = selected_ticker
            st.cache_data.clear()
            st.rerun()

    ticker = get_selected_ticker()

    st.divider()
    st.subheader(f"📈 {ticker} — Historical Data")

    with st.spinner(f"Loading {ticker}..."):
        co = load_company(ticker)

    if co is None:
        st.error(f"Could not load {ticker}.")
        st.stop()

    with st.spinner("Loading history..."):
        history = load_history(co.company_id)

    if not history:
        st.info(f"No history for **{ticker}** yet. Scores are recorded each time CS3 runs.")
        st.stop()

    st.success(f"✓ {len(history)} assessments")

    # Trend line
    trend = pd.DataFrame([
        {"Date": s.assessment_date, "Score": s.overall_score}
        for s in reversed(history)
    ])
    fig = px.line(trend, x="Date", y="Score", markers=True, line_shape="spline")
    fig.update_layout(yaxis_range=[0, 100], hovermode="x unified", height=400)
    fig.update_traces(line=dict(color="#3b82f6", width=3), marker=dict(size=8))
    st.plotly_chart(fig, use_container_width=True)

    # Stats
    latest   = history[0].overall_score
    earliest = history[-1].overall_score
    change   = latest - earliest
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Current", f"{latest:.1f}")
    col2.metric("Initial",  f"{earliest:.1f}")
    col3.metric("Change",   f"{change:+.1f}", delta=f"{change:+.1f}")
    col4.metric("Volatility σ", f"{pd.Series([s.overall_score for s in history]).std():.2f}")

    st.divider()

    # Dimension changes
    section_header("Dimension Changes")
    latest_dims   = history[0].dimension_scores
    earliest_dims = history[-1].dimension_scores
    changes = [{
        "Dimension": d.replace("_", " ").title(),
        "Current":   round(latest_dims[d], 1),
        "Initial":   round(earliest_dims.get(d, latest_dims[d]), 1),
        "Change":    round(latest_dims[d] - earliest_dims.get(d, latest_dims[d]), 1),
    } for d in latest_dims]
    df = pd.DataFrame(changes).sort_values("Change", ascending=False)

    def style_chg(val):
        if val > 0:  return "background-color:#d1fae5;color:#065f46"
        if val < 0:  return "background-color:#fee2e2;color:#991b1b"
        return ""

    st.dataframe(df.style.map(style_chg, subset=["Change"]),
                 use_container_width=True, hide_index=True)