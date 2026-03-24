"""
Task 9.6 — Portfolio Dashboard (lazy load)

WAVE 2 ADDITIONS:
- Task 6: "Run Due Diligence" agentic panel in Company Detail view
- Task 7: IC Memo download button wired (always visible)
- Task 8: LP Letter download button wired (always visible)

WINDOWS ASYNC FIX:
Uses a dedicated background thread with its own persistent event loop.
This avoids the "Event loop is closed" error on Windows caused by
asyncio.run() closing the loop while httpx is still cleaning up connections.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import asyncio
import threading
import requests
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from streamlit_ui.utils.theme import apply_page_theme, page_header, section_header
from app.services.integration.portfolio_data_service import get_portfolio_data_service
from app.services.tracking.history_tracker import get_history_tracker
from dashboard.components.evidence_display import render_evidence_summary_table
from streamlit_ui.utils.api_client import APIClient

# Task 7 — IC Memo download button
from ic_memo_generator.ic_memo_generator import render_ic_memo_download_button

# Task 8 — LP Letter download button
from lp_letter_generator.lp_letter_generator import render_lp_letter_download_button

def _api_base() -> str:
    return APIClient().base_url
st.set_page_config(
    page_title="Portfolio Dashboard | Org-AI-R",
    page_icon="📊",
    layout="wide",
)
apply_page_theme()
page_header("Portfolio Dashboard", "Integrated CS1-CS4 view for IC meetings")

# ── Known tickers ─────────────────────────────────────────────────────────────
KNOWN_TICKERS = [
    "AAPL", "NVDA", "MSFT", "AMZN", "NFLX",
    "JPM", "GS", "WMT", "TGT", "DG",
    "UNH", "HCA", "GE", "DE", "CAT",
    "ADP", "PAYX",
]


# ── Thread-based async runner (Windows-safe) ──────────────────────────────────
# A single background thread owns a persistent event loop.
# All coroutines are submitted to that loop from the main Streamlit thread.
# This avoids asyncio.run() closing the loop mid-cleanup on Windows.

_loop: asyncio.AbstractEventLoop = asyncio.new_event_loop()
_thread = threading.Thread(target=_loop.run_forever, daemon=True)
_thread.start()


def run_async(coro):
    """Run a coroutine on the background loop and return the result synchronously."""
    future = asyncio.run_coroutine_threadsafe(coro, _loop)
    return future.result(timeout=120)


# ── Data loaders ──────────────────────────────────────────────────────────────

@st.cache_data(ttl=300, show_spinner=False)
def load_company(ticker: str):
    """Load a single company view — cached 5 min per ticker."""
    svc = get_portfolio_data_service()
    return run_async(svc.get_company_view(ticker))


@st.cache_data(ttl=300, show_spinner=False)
def load_history(company_id: str, limit: int = 20):
    async def _load():
        tracker = get_history_tracker()
        await tracker.initialize()
        return await tracker.get_company_history(company_id, limit)
    return run_async(_load())


def get_selected_ticker() -> str:
    return st.session_state.get("active_ticker", KNOWN_TICKERS[0])


def _api_base() -> str:
    return st.session_state.get("api_base", "http://localhost:8000/api/v1")


# ── Task 6: agentic panel ─────────────────────────────────────────────────────

def render_agentic_panel(ticker: str) -> None:
    section_header("🤖 Agentic Due Diligence")

    col_sel, col_btn = st.columns([3, 1])
    with col_sel:
        assessment_type = st.selectbox(
            "Assessment Type",
            options=["full", "screening", "limited"],
            format_func=lambda x: {
                "full":      "Full  — SEC + Scoring + Evidence + Value Creation",
                "screening": "Screening  — SEC + Scoring only (fast)",
                "limited":   "Limited  — SEC + Scoring + Evidence",
            }[x],
            key=f"dd_assessment_type_{ticker}",
        )
    with col_btn:
        st.write("")
        st.write("")
        run_clicked = st.button(
            "▶ Run Due Diligence",
            type="primary",
            use_container_width=True,
            key=f"dd_run_{ticker}",
        )

    result_key = f"dd_result_{ticker}"

    if run_clicked:
        st.session_state.pop(result_key, None)
        with st.spinner(
            "⏳ Running agentic workflow — 30–90 seconds…\n\n"
            "SEC Analyst → Scorer → Evidence Agent → Value Creator"
        ):
            try:
                resp = requests.post(
                    f"{_api_base()}/due-diligence",
                    json={"company_id": ticker, "assessment_type": assessment_type},
                    timeout=180,
                )
                resp.raise_for_status()
                st.session_state[result_key] = resp.json()
                st.rerun()
            except requests.exceptions.Timeout:
                st.error("⏱️ Timed out. Try again or run from CLI.")
            except requests.exceptions.HTTPError as exc:
                code = exc.response.status_code if exc.response else "?"
                detail = ""
                try:
                    detail = exc.response.json().get("detail", "")
                except Exception:
                    pass
                st.error(f"❌ API error {code}: {detail or str(exc)}")
            except Exception as exc:
                st.error(f"❌ {exc}")

    result = st.session_state.get(result_key)
    if not result:
        st.caption("No assessment run yet. Click **▶ Run Due Diligence** to start.")
        return

    completed = (result.get("completed_at") or "")[:19]
    st.success(f"✅ Assessment complete — {completed}")

    # HITL warning
    if result.get("requires_approval"):
        reason     = result.get("approval_reason") or "Score outside normal range"
        status_val = result.get("approval_status") or "pending"
        st.warning(
            f"⚠️ **Human-in-the-Loop triggered**\n\n"
            f"Reason: {reason}\n\nApproval status: `{status_val}`"
        )

    # Score metrics
    scoring = result.get("scoring_result") or {}
    org_air = scoring.get("org_air")
    vr      = scoring.get("vr_score")
    hr      = scoring.get("hr_score")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Org-AI-R",        f"{org_air:.1f}" if org_air is not None else "—")
    m2.metric("V^R",             f"{vr:.1f}"      if vr      is not None else "—")
    m3.metric("H^R",             f"{hr:.1f}"      if hr      is not None else "—")
    m4.metric("Assessment Type", result.get("assessment_type", "—").title())

    st.divider()

    # Evidence justifications
    evidence_j = result.get("evidence_justifications")
    if evidence_j:
        section_header("Evidence Justifications")
        for dim, j in evidence_j.items():
            if not isinstance(j, dict):
                continue
            with st.expander(f"📄 {dim.replace('_', ' ').title()}  —  score: {j.get('score', '?')}"):
                st.write(j.get("summary", "No summary."))
                gaps = j.get("gaps", [])
                if gaps:
                    st.warning("**Gaps:** " + " · ".join(gaps))
        st.divider()

    # Value creation plan
    vc_plan = result.get("value_creation_plan")
    if vc_plan:
        section_header("Value Creation Plan")
        if isinstance(vc_plan, dict):
            for k, v in vc_plan.items():
                st.markdown(f"**{k.replace('_', ' ').title()}:** {v}")
        else:
            st.write(vc_plan)
        st.divider()

    # Audit trail
    messages = result.get("messages") or []
    if messages:
        with st.expander(f"📋 Agent Audit Trail ({len(messages)} messages)"):
            for msg in messages:
                agent   = msg.get("agent_name", "system")
                ts      = (msg.get("timestamp") or "")[:19]
                content = msg.get("content", "")
                role    = msg.get("role", "assistant")
                icon    = {"assistant": "🤖", "system": "⚙️", "tool": "🔧", "user": "👤"}.get(role, "💬")
                st.markdown(f"**{icon} {agent}** `{ts}`\n\n{content}")
                st.divider()


# ── View selector ─────────────────────────────────────────────────────────────

st.markdown("**Select View:**")
views = ["📊 Portfolio Overview", "🏢 Company Detail", "📈 Historical Trends"]
selected_view = st.radio("view", views, horizontal=True, label_visibility="collapsed")
st.divider()

# ── Sidebar ───────────────────────────────────────────────────────────────────

st.sidebar.subheader("Quick Company Selector")
ticker = st.sidebar.selectbox("Select Company", KNOWN_TICKERS, key="ticker_select")
load_clicked = st.sidebar.button("🔍 Load Company", use_container_width=True)

# Only clear cache on explicit button click — not on every rerun
if load_clicked:
    st.session_state["active_ticker"] = ticker
    st.cache_data.clear()
    st.rerun()
elif "active_ticker" not in st.session_state:
    st.session_state["active_ticker"] = KNOWN_TICKERS[0]

st.sidebar.divider()
st.sidebar.caption(f"**Currently loaded:** {st.session_state.get('active_ticker', 'None')}")
st.sidebar.caption("💡 Use Company Detail view to load individual company data")

# ── View 1: Portfolio Overview ────────────────────────────────────────────────

if selected_view == "📊 Portfolio Overview":
    section_header("📊 Portfolio Overview")
    st.info("Loads all companies — use **Company Detail** for a fast single-company view.")

    if st.button("Load Full Portfolio"):
        with st.spinner("Loading all companies from CS3..."):
            svc = get_portfolio_data_service()
            companies = run_async(svc.get_portfolio_view("default"))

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
            section_header("V^R vs H^R Map")
            df_full = pd.DataFrame([{
                "Ticker": c.ticker, "V^R": round(c.vr_score, 1),
                "H^R": round(c.hr_score, 1), "Org-AI-R": round(c.org_air, 1),
                "Sector": c.sector,
            } for c in companies])
            fig = px.scatter(
                df_full, x="V^R", y="H^R", size="Org-AI-R", color="Sector",
                hover_name="Ticker", title="Portfolio AI-Readiness Map",
                range_x=[0, 100], range_y=[0, 100],
            )
            fig.add_hline(y=60, line_dash="dash", line_color="gray")
            fig.add_vline(x=60, line_dash="dash", line_color="gray")
            fig.update_layout(height=500)
            st.plotly_chart(fig, use_container_width=True)

# ── View 2: Company Detail ────────────────────────────────────────────────────

elif selected_view == "🏢 Company Detail":
    section_header("🏢 Company Detail")
    st.info("💡 Select a company and click Load Data.")

    col1, col2 = st.columns([3, 1])
    with col1:
        selected_ticker = st.selectbox(
            "Select Company to Load", KNOWN_TICKERS,
            index=KNOWN_TICKERS.index(get_selected_ticker()) if get_selected_ticker() in KNOWN_TICKERS else 0,
            key="company_detail_ticker",
        )
    with col2:
        st.write("")
        st.write("")
        if st.button("🔍 Load Data", type="primary", use_container_width=True):
            st.session_state["active_ticker"] = selected_ticker
            st.session_state["company_loaded"] = True
            st.cache_data.clear()
            st.rerun()

    ticker = get_selected_ticker()
    st.divider()

# Only load if user has explicitly clicked Load Data
    if "company_loaded" not in st.session_state:
        st.info("👆 Select a company above and click **🔍 Load Data** to begin.")
        st.stop()

    st.subheader(f"📊 {ticker}")
    with st.spinner(f"Loading {ticker}..."):
        co = load_company(ticker)

    if co is None:
        st.error(f"Could not load {ticker}.")
        st.stop()

    # Score metrics
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Org-AI-R", f"{co.org_air:.1f}")
    delta = co.delta_since_entry
    col2.metric("Δ Entry", f"{delta:+.1f}", delta=f"{delta:+.1f}",
                delta_color="normal" if delta >= 0 else "inverse")
    ci = co.confidence_interval
    col3.metric("CI", f"[{ci[0]:.1f}, {ci[1]:.1f}]")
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
        scores = [float(v) for v in co.dimension_scores.values()]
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

    # Evidence summary (gated behind expander — avoids auto-calling RAG pipeline)
    with st.expander("📊 Evidence Summary (click to load)"):
        svc = get_portfolio_data_service()
        justifications = run_async(svc.get_justification(ticker, dimension="all")) or {}
        if justifications:
            render_evidence_summary_table(justifications)
        else:
            st.info("No evidence justifications available.")

    st.divider()

    # ── Tasks 7 & 8 — Download buttons (always visible) ──────────────────────
    section_header("📥 Download Reports")
    dl1, dl2 = st.columns(2)
    with dl1:
        render_ic_memo_download_button(ticker)
    with dl2:
        render_lp_letter_download_button(ticker)

    st.divider()

    # ── Task 6 — Agentic panel ────────────────────────────────────────────────
    render_agentic_panel(ticker)

# ── View 3: Historical Trends ─────────────────────────────────────────────────

elif selected_view == "📈 Historical Trends":
    section_header("📈 Historical Trends")
    ticker = get_selected_ticker()
    st.subheader(f"Assessment History — {ticker}")

    with st.spinner(f"Loading history for {ticker}..."):
        history = load_history(ticker, limit=20)

    if not history:
        st.info(f"No historical assessments found for {ticker}.")
        st.stop()

    rows = []
    for snapshot in history:
        rows.append({
            "Date":     snapshot.assessment_date.strftime("%Y-%m-%d")
                        if hasattr(snapshot.assessment_date, "strftime")
                        else str(snapshot.assessment_date),
            "Org-AI-R": round(snapshot.overall_score, 1),
            "Fund ID":  snapshot.fund_id,
        })

    df_hist = pd.DataFrame(rows)
    fig = px.line(df_hist, x="Date", y="Org-AI-R",
                  markers=True, title=f"{ticker} — Org-AI-R over Time")
    fig.update_layout(yaxis_range=[0, 100], height=400)
    st.plotly_chart(fig, use_container_width=True)
    st.dataframe(df_hist, use_container_width=True, hide_index=True)