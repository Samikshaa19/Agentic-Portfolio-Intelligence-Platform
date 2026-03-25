"""
streamlit_ui/pages/investment_tracker.py

BONUS: Investment Tracker with ROI Dashboard (+5 pts)

Streamlit page that renders the full investment performance dashboard.
All data comes from CS1-CS4 via InvestmentTracker — no mock data.

Add to streamlit_ui/home.py:
    st.page_link("pages/investment_tracker.py", label="💰 Investment Tracker", icon="💰")
"""
from __future__ import annotations

import asyncio
import threading
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from investment_tracker.investment_tracker import (
    CompanyROI,
    FundROISummary,
    get_investment_tracker,
    STATUS_ON_TRACK,
    STATUS_AT_RISK,
    STATUS_WATCH,
)

st.set_page_config(
    page_title="Investment Tracker | Org-AI-R",
    page_icon="💰",
    layout="wide",
)

# Apply plotly dark template globally
pio.templates.default = "plotly_dark"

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
        .stMultiSelect > div > div,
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

        /* Metrics */
        [data-testid="stMetricValue"] { color: var(--text-primary) !important; }
        [data-testid="stMetricLabel"] { color: var(--text-secondary) !important; }

        /* Alerts */
        .stAlert {
            border-radius: 16px;
            background: var(--card-bg) !important;
            border: 1px solid rgba(255,255,255,0.05);
        }

        /* DataFrames */
        .dataframe {
            border-radius: 16px !important;
            overflow: hidden !important;
            box-shadow: var(--shadow-card);
            background: var(--card-bg) !important;
            border: 1px solid rgba(255,255,255,0.05) !important;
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

# ── Constants ──────────────────────────────────────────────────────────────────

KNOWN_TICKERS = [
     "NVDA","JPM", "GS", "WMT", "TGT", "DG",
    "UNH", "HCA", "GE", "DE", "CAT",
    "ADP", "PAYX",
]

STATUS_COLOR = {
    STATUS_ON_TRACK: "#22c55e",
    STATUS_AT_RISK:  "#ef4444",
    STATUS_WATCH:    "#f97316",
}
STATUS_EMOJI = {
    STATUS_ON_TRACK: "✅",
    STATUS_AT_RISK:  "🔴",
    STATUS_WATCH:    "🟡",
}


# ── Cached loaders ─────────────────────────────────────────────────────────────

def _run(coro):
    """
    Run an async coroutine safely inside Streamlit.

    Reuses a persistent event loop stored in session_state so that
    async clients (httpx, etc.) don't see a closed loop between calls.
    """
    if "event_loop" not in st.session_state or st.session_state["event_loop"].is_closed():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        st.session_state["event_loop"] = loop
    else:
        loop = st.session_state["event_loop"]
        asyncio.set_event_loop(loop)
    return loop.run_until_complete(coro)


# ── Non-blocking tracker initialisation ────────────────────────────────────────
# Module-level dict is shared across all Streamlit reruns in the same process.
# The background thread writes here; the main thread only reads (no blocking).
_T: dict = {"status": "idle", "obj": None, "error": ""}
_T_LOCK = threading.Lock()


def _launch_tracker_init() -> None:
    """Start background init exactly once. Safe to call on every rerun."""
    with _T_LOCK:
        if _T["status"] != "idle":
            return          # already running or done
        _T["status"] = "starting"

    def _worker() -> None:
        try:
            tracker = get_investment_tracker()
            with _T_LOCK:
                _T["obj"]    = tracker
                _T["status"] = "done"
        except Exception as exc:  # noqa: BLE001
            with _T_LOCK:
                _T["error"]  = str(exc)
                _T["status"] = "error"

    threading.Thread(target=_worker, daemon=True, name="tracker-init").start()


def _tracker_status() -> str:
    with _T_LOCK:
        return _T["status"]


def _tracker_obj():
    with _T_LOCK:
        return _T["obj"]


def _tracker_error() -> str:
    with _T_LOCK:
        return _T["error"]


def _reset_tracker() -> None:
    with _T_LOCK:
        _T["status"] = "idle"
        _T["obj"]    = None
        _T["error"]  = ""


@st.cache_data(ttl=300, show_spinner=False)
def load_fund_roi(fund_id: str) -> FundROISummary:
    return _run(_tracker_obj().get_fund_roi_summary(fund_id))


@st.cache_data(ttl=300, show_spinner=False)
def load_company_roi(ticker: str) -> CompanyROI:
    return _run(_tracker_obj().get_company_roi(ticker))


# ── Shared styler helpers (used in multiple tabs) ──────────────────────────────

def _color_score(val):
    try:
        v = float(str(val).replace("$", "").replace(",", "").replace("x", "").replace("%", ""))
    except (ValueError, AttributeError):
        return ""
    if v >= 70:  return "background-color:#bbf7d0;color:#14532d"
    if v >= 50:  return "background-color:#fef08a;color:#713f12"
    return "background-color:#fecaca;color:#7f1d1d"


def _color_delta(val):
    try:
        v = float(str(val).replace("$", "").replace(",", "").replace("%", ""))
    except (ValueError, AttributeError):
        return ""
    return ("background-color:#bbf7d0;color:#14532d" if v >= 0
            else "background-color:#fecaca;color:#7f1d1d")


# ── Sidebar ────────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("""
        <div class="sidebar-title">
            <h2>💰 Investment Tracker</h2>
            <p>Portfolio ROI powered by CS1-CS4</p>
        </div>
    """, unsafe_allow_html=True)

    st.markdown('<div class="sidebar-stat"><div style="font-size:0.8rem;color:#94a3b8;font-weight:600;text-transform:uppercase;letter-spacing:0.5px;margin-bottom:0.5rem;">⚙️ Controls</div>', unsafe_allow_html=True)
    fund_id = st.text_input("Fund ID", value="default")
    st.markdown('</div>', unsafe_allow_html=True)

    st.markdown("""
        <div class="sidebar-stat">
            <div style="font-size:0.8rem;color:#94a3b8;font-weight:600;text-transform:uppercase;
                        letter-spacing:0.5px;margin-bottom:0.5rem;">ℹ️ Info</div>
            <div style="font-size:0.85rem;color:#cbd5e1;line-height:1.6;">
                All data from CS1–CS4.<br>Stop CS3 to verify live integration.
            </div>
        </div>
    """, unsafe_allow_html=True)

# ── Kick off tracker init immediately (non-blocking) ──────────────────────────
_launch_tracker_init()

# Poll until ready — each iteration returns in <1 s, keeping WebSocket alive
_status = _tracker_status()
if _status in ("idle", "starting"):
    st.info("⏳ Initializing portfolio service… (first load: 10–30 s)")
    time.sleep(1)
    st.rerun()
elif _status == "error":
    st.error(f"**Portfolio service failed to start:** {_tracker_error()}")
    st.warning(
        "The FastAPI backend (localhost:8000) may already hold the ChromaDB file lock. "
        "Stop the backend, then reload this page."
    )
    if st.button("🔄 Retry initialization"):
        _reset_tracker()
        st.rerun()
    st.stop()
# _status == "done" → fall through to render the page

# ── Hero Header ────────────────────────────────────────────────────────────────

st.markdown("""
    <div class="hero-section">
        <div class="hero-content">
            <div class="hero-title">💰 Investment Tracker</div>
            <div class="hero-subtitle">Portfolio ROI powered by CS1-CS4 — AI-readiness impact on enterprise value</div>
        </div>
    </div>
""", unsafe_allow_html=True)

# ── Main tabs ──────────────────────────────────────────────────────────────────

tab_fund, tab_detail, tab_compare = st.tabs([
    "📊 Fund Overview",
    "🏢 Company Detail",
    "📈 Compare Companies",
])


# ══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Fund Overview
# ══════════════════════════════════════════════════════════════════════════════

with tab_fund:
    col_hdr, col_btn = st.columns([6, 1])
    with col_hdr:
        st.caption("Loads **all companies** in the fund from CS1-CS4.")
    with col_btn:
        if st.button("🔄 Refresh", key="refresh_fund", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    with st.spinner("Loading full portfolio ROI from CS1-CS4..."):
        try:
            summary: FundROISummary = load_fund_roi(fund_id)
        except Exception as e:
            st.error(f"Failed to load portfolio: {e}")
            st.info("Ensure CS1, CS2, CS3 services are running on localhost:8000.")
            st.stop()

    # KPI strip
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Fund-AI-R", f"{summary.fund_air:.1f}")
    k2.metric("Companies", summary.company_count)
    k3.metric("Total EV",
              f"${summary.total_ev_mm/1000:.1f}B" if summary.total_ev_mm >= 1000
              else f"${summary.total_ev_mm:.0f}M")
    k4.metric("EV Uplift",
              f"${summary.total_ev_uplift_mm/1000:.1f}B" if abs(summary.total_ev_uplift_mm) >= 1000
              else f"${summary.total_ev_uplift_mm:.0f}M",
              delta=f"{summary.total_ev_uplift_pct:+.1f}%")
    k5.metric("Avg MOIC", f"{summary.avg_moic:.2f}x")
    k6.metric("Avg IRR (est)", f"{summary.avg_irr_est_pct:.1f}%")

    st.divider()

    col_pie, col_top = st.columns([1, 2])
    with col_pie:
        st.markdown("#### Portfolio Health")
        fig_pie = go.Figure(go.Pie(
            labels=["On Track", "Watch", "At Risk"],
            values=[summary.on_track_count, summary.watch_count, summary.at_risk_count],
            hole=0.55,
            marker_colors=["#22c55e", "#f97316", "#ef4444"],
            textinfo="label+value",
        ))
        fig_pie.update_layout(margin=dict(t=0, b=0, l=0, r=0),
                              height=240, showlegend=False)
        st.plotly_chart(fig_pie, use_container_width=True)

    with col_top:
        st.markdown("#### 🏆 Top 3 Performers by EV Uplift")
        for rank, co in enumerate(
            sorted(summary.companies, key=lambda c: c.ev_uplift_mm, reverse=True)[:3], 1
        ):
            badge = ["🥇", "🥈", "🥉"][rank - 1]
            st.markdown(
                f"{badge} **{co.ticker}** — {co.name}  \n"
                f"EV Uplift **${co.ev_uplift_mm:,.0f}M** ({co.ev_uplift_pct:+.1f}%) · "
                f"MOIC **{co.moic:.2f}x** · IRR **{co.irr_est_pct:.1f}%** · "
                f"Org-AI-R {co.current_org_air:.1f} (Δ{co.delta_org_air:+.1f})"
            )

    st.divider()

    # Scatter map
    st.markdown('<div class="section-title">AI-Readiness Map vs EV Uplift</div>', unsafe_allow_html=True)
    scatter_df = pd.DataFrame([{
        "ticker": c.ticker, "name": c.name,
        "vr_score": c.vr_score, "hr_score": c.hr_score,
        "org_air": c.current_org_air, "ev_uplift_mm": c.ev_uplift_mm,
        "moic": c.moic, "irr": c.irr_est_pct,
    } for c in summary.companies])

    fig_scatter = px.scatter(
        scatter_df, x="vr_score", y="hr_score",
        size="org_air", color="ev_uplift_mm",
        color_continuous_scale="RdYlGn",
        hover_name="name",
        hover_data={"ticker": True, "moic": True, "irr": True,
                    "ev_uplift_mm": True, "vr_score": False, "hr_score": False},
        labels={"vr_score": "V^R", "hr_score": "H^R", "ev_uplift_mm": "EV Uplift ($M)"},
        title="Bubble size = Org-AI-R · Colour = EV Uplift ($M)",
    )
    fig_scatter.add_hline(y=60, line_dash="dash", line_color="gray",
                          annotation_text="H^R Threshold")
    fig_scatter.add_vline(x=60, line_dash="dash", line_color="gray",
                          annotation_text="V^R Threshold")
    st.plotly_chart(fig_scatter, use_container_width=True)

    # Full ROI table
    st.markdown('<div class="section-title">Full Portfolio ROI Table</div>', unsafe_allow_html=True)
    table_df = pd.DataFrame([{
        "Ticker":        c.ticker,
        "Name":          c.name,
        "Sector":        c.sector.replace("_", " ").title(),
        "Status":        f"{STATUS_EMOJI[c.status]} {c.status.replace('_',' ').title()}",
        "Entry Score":   c.entry_org_air,
        "Current Score": c.current_org_air,
        "Δ Score":       c.delta_org_air,
        "Entry EV $M":   c.entry_ev_mm,
        "Current EV $M": c.current_ev_mm,
        "Uplift $M":     c.ev_uplift_mm,
        "Uplift %":      c.ev_uplift_pct,
        "MOIC":          c.moic,
        "IRR %":         c.irr_est_pct,
        "EBITDA Base %": c.ebitda.base_pct,
    } for c in sorted(summary.companies, key=lambda x: x.ev_uplift_mm, reverse=True)])

    st.dataframe(
        table_df.style
        .map(_color_score, subset=["Current Score", "MOIC"])
        .map(_color_delta, subset=["Uplift $M", "Uplift %", "Δ Score"])
        .format({
            "Entry Score": "{:.1f}", "Current Score": "{:.1f}", "Δ Score": "{:+.1f}",
            "Entry EV $M": "${:,.0f}", "Current EV $M": "${:,.0f}",
            "Uplift $M": "${:,.0f}", "Uplift %": "{:+.1f}%",
            "MOIC": "{:.2f}x", "IRR %": "{:.1f}%", "EBITDA Base %": "{:.2f}%",
        }),
        use_container_width=True, hide_index=True,
    )

    # EBITDA grouped bar
    st.markdown('<div class="section-title">EBITDA Impact Scenarios</div>', unsafe_allow_html=True)
    ebitda_df = pd.DataFrame([{
        "Ticker":       c.ticker,
        "Conservative": c.ebitda.conservative_pct,
        "Base":         c.ebitda.base_pct,
        "Optimistic":   c.ebitda.optimistic_pct,
    } for c in sorted(summary.companies, key=lambda x: x.ebitda.base_pct, reverse=True)])

    fig_ebitda = go.Figure()
    for col, color in [("Conservative", "#94a3b8"), ("Base", "#3b82f6"), ("Optimistic", "#22c55e")]:
        fig_ebitda.add_trace(go.Bar(
            name=col, x=ebitda_df["Ticker"], y=ebitda_df[col], marker_color=color,
        ))
    fig_ebitda.update_layout(
        barmode="group", title="EBITDA Uplift Scenarios (%)",
        xaxis_title="Company", yaxis_title="EBITDA Uplift (%)",
        legend_title="Scenario", height=380,
    )
    st.plotly_chart(fig_ebitda, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Company Detail  (one card per selected ticker)
# ══════════════════════════════════════════════════════════════════════════════

with tab_detail:

    col_hdr, col_btn = st.columns([6, 1])
    with col_hdr:
        selected_tickers_detail = st.multiselect(
            "Select companies to view",
            options=KNOWN_TICKERS,
            default=KNOWN_TICKERS[:3],
            key="detail_multiselect",
            help="Select one or more companies to load their full ROI detail.",
        )
    with col_btn:
        st.markdown("&nbsp;", unsafe_allow_html=True)  # vertical align
        if st.button("🔄 Refresh", key="refresh_detail", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    if not selected_tickers_detail:
        st.info("Select one or more companies above to view their ROI detail.")
        st.stop()

    st.caption(
        f"Showing **{len(selected_tickers_detail)}** "
        f"{'company' if len(selected_tickers_detail)==1 else 'companies'}: "
        + ", ".join(selected_tickers_detail)
    )
    st.divider()

    for ticker in selected_tickers_detail:
        with st.spinner(f"Loading {ticker}..."):
            try:
                roi: CompanyROI = load_company_roi(ticker)
            except ValueError as e:
                st.warning(f"**{ticker}**: {e}")
                continue
            except Exception as e:
                st.error(f"**{ticker}**: {e}")
                continue

        color = STATUS_COLOR[roi.status]
        emoji = STATUS_EMOJI[roi.status]
        st.markdown(
            f"### {roi.ticker} — {roi.name} "
            f'<span style="background:{color};color:white;padding:3px 12px;'
            f'border-radius:6px;font-size:0.8rem">'
            f'{emoji} {roi.status.replace("_"," ").title()}</span>',
            unsafe_allow_html=True,
        )
        st.caption(
            f"{roi.sector.replace('_',' ').title()} · "
            f"Evidence: {roi.evidence_count} signals · "
            f"As of {roi.as_of.strftime('%Y-%m-%d %H:%M UTC')}"
        )

        # Row 1 — Score metrics
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Entry Org-AI-R",   f"{roi.entry_org_air:.1f}")
        c2.metric("Current Org-AI-R", f"{roi.current_org_air:.1f}",
                  delta=f"{roi.delta_org_air:+.1f} pts")
        c3.metric("V^R Score",        f"{roi.vr_score:.1f}")
        c4.metric("H^R Score",        f"{roi.hr_score:.1f}")

        # Row 2 — Return metrics
        c5, c6, c7, c8 = st.columns(4)
        c5.metric("Entry EV",      f"${roi.entry_ev_mm:,.0f}M")
        c6.metric("EV Uplift",     f"${roi.ev_uplift_mm:,.0f}M",
                  delta=f"{roi.ev_uplift_pct:+.1f}%")
        c7.metric("MOIC",          f"{roi.moic:.2f}x")
        c8.metric("IRR (est)",     f"{roi.irr_est_pct:.1f}%")

        left, right = st.columns(2)
        with left:
            fig_gauge = go.Figure(go.Indicator(
                mode="gauge+number+delta",
                value=roi.current_org_air,
                delta={"reference": roi.entry_org_air, "valueformat": ".1f"},
                gauge={
                    "axis": {"range": [0, 100]},
                    "steps": [
                        {"range": [0,  40], "color": "#fecaca"},
                        {"range": [40, 60], "color": "#fef08a"},
                        {"range": [60, 80], "color": "#bbf7d0"},
                        {"range": [80,100], "color": "#86efac"},
                    ],
                    "threshold": {"line": {"color": "#1d4ed8", "width": 3},
                                  "thickness": 0.75, "value": roi.entry_org_air},
                    "bar": {"color": "#2563eb"},
                },
                title={"text": f"Org-AI-R — {roi.ticker} (blue = entry)"},
            ))
            fig_gauge.update_layout(height=260, margin=dict(t=40, b=0, l=0, r=0))
            st.plotly_chart(fig_gauge, use_container_width=True)

        with right:
            fig_wf = go.Figure(go.Waterfall(
                orientation="v",
                measure=["absolute", "relative", "total"],
                x=["Entry EV", "AI Uplift", "Current EV"],
                y=[roi.entry_ev_mm, roi.ev_uplift_mm, roi.current_ev_mm],
                connector={"line": {"color": "#64748b"}},
                increasing={"marker": {"color": "#22c55e"}},
                decreasing={"marker": {"color": "#ef4444"}},
                totals={"marker": {"color": "#3b82f6"}},
                text=[f"${roi.entry_ev_mm:,.0f}M",
                      f"${roi.ev_uplift_mm:+,.0f}M",
                      f"${roi.current_ev_mm:,.0f}M"],
                textposition="outside",
            ))
            fig_wf.update_layout(
                title=f"EV Waterfall — {roi.ticker}",
                yaxis_title="Enterprise Value ($M)",
                height=260, showlegend=False,
            )
            st.plotly_chart(fig_wf, use_container_width=True)

        with st.expander(f"📊 EBITDA Scenarios — {roi.ticker}", expanded=False):
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Conservative",  f"{roi.ebitda.conservative_pct:.2f}%")
            s2.metric("Base",          f"{roi.ebitda.base_pct:.2f}%")
            s3.metric("Optimistic",    f"{roi.ebitda.optimistic_pct:.2f}%")
            s4.metric("Risk-Adjusted", f"{roi.ebitda.risk_adjusted_pct:.2f}%")
            st.caption(
                f"Δ Org-AI-R = {roi.ebitda.delta_air:+.1f} pts · H^R = {roi.hr_score:.1f} · "
                f"CI: [{roi.confidence_interval[0]:.1f}, {roi.confidence_interval[1]:.1f}]"
            )

        st.divider()


# ══════════════════════════════════════════════════════════════════════════════
# TAB 3 — Compare Companies
# ══════════════════════════════════════════════════════════════════════════════

with tab_compare:

    col_hdr, col_btn = st.columns([6, 1])
    with col_hdr:
        selected_tickers_compare = st.multiselect(
            "Select companies to compare",
            options=KNOWN_TICKERS,
            default=KNOWN_TICKERS[:4],
            key="compare_multiselect",
            help="Select 2 or more companies to compare side-by-side.",
        )
    with col_btn:
        st.markdown("&nbsp;", unsafe_allow_html=True)  # vertical align
        if st.button("🔄 Refresh", key="refresh_compare", use_container_width=True):
            st.cache_data.clear()
            st.rerun()

    if len(selected_tickers_compare) < 2:
        st.info("Select **2 or more** companies above to compare them.")
        st.stop()

    rois: list[CompanyROI] = []
    progress = st.progress(0, text="Loading selected companies...")
    for i, ticker in enumerate(selected_tickers_compare):
        try:
            rois.append(load_company_roi(ticker))
        except Exception as e:
            st.warning(f"{ticker}: {e}")
        progress.progress((i + 1) / len(selected_tickers_compare),
                          text=f"Loaded {ticker} ({i+1}/{len(selected_tickers_compare)})")
    progress.empty()

    if not rois:
        st.error("No data loaded. Check CS1-CS4 services.")
        st.stop()

    st.caption(f"Comparing **{len(rois)} companies**: {', '.join(r.ticker for r in rois)}")
    st.divider()

    cmp_df = pd.DataFrame([{
        "Ticker":        r.ticker,
        "Org-AI-R":      r.current_org_air,
        "Δ Score":       r.delta_org_air,
        "V^R":           r.vr_score,
        "H^R":           r.hr_score,
        "EV Uplift $M":  r.ev_uplift_mm,
        "MOIC":          r.moic,
        "IRR %":         r.irr_est_pct,
        "EBITDA Base %": r.ebitda.base_pct,
        "Status":        f"{STATUS_EMOJI[r.status]} {r.status.replace('_',' ').title()}",
    } for r in rois])

    st.markdown('<div class="section-title">Side-by-Side Comparison</div>', unsafe_allow_html=True)
    st.dataframe(
        cmp_df.style
        .map(_color_score, subset=["Org-AI-R", "MOIC"])
        .map(_color_delta, subset=["Δ Score", "EV Uplift $M"])
        .format({
            "Org-AI-R": "{:.1f}", "Δ Score": "{:+.1f}",
            "V^R": "{:.1f}", "H^R": "{:.1f}",
            "EV Uplift $M": "${:,.0f}", "MOIC": "{:.2f}x",
            "IRR %": "{:.1f}%", "EBITDA Base %": "{:.2f}%",
        }),
        use_container_width=True, hide_index=True,
    )

    st.divider()
    st.markdown('<div class="section-title">Visual Comparison</div>', unsafe_allow_html=True)

    def _bar(df, x, y, title, color="#3b82f6", color_by_sign=False):
        marker_colors = (
            ["#22c55e" if v >= 0 else "#ef4444" for v in df[y]]
            if color_by_sign else color
        )
        fig = go.Figure(go.Bar(
            x=df[x], y=df[y],
            marker_color=marker_colors,
            text=[f"{v:.1f}" for v in df[y]],
            textposition="outside",
        ))
        fig.update_layout(title=title, height=300,
                          margin=dict(t=40, b=0, l=0, r=0), showlegend=False)
        return fig

    r1l, r1r = st.columns(2)
    r2l, r2r = st.columns(2)

    with r1l:
        st.plotly_chart(_bar(cmp_df, "Ticker", "Org-AI-R", "Current Org-AI-R"),
                        use_container_width=True)
    with r1r:
        st.plotly_chart(_bar(cmp_df, "Ticker", "Δ Score", "Score Δ Since Entry",
                             color_by_sign=True), use_container_width=True)
    with r2l:
        st.plotly_chart(_bar(cmp_df, "Ticker", "EV Uplift $M", "EV Uplift ($M)",
                             color_by_sign=True), use_container_width=True)
    with r2r:
        st.plotly_chart(_bar(cmp_df, "Ticker", "MOIC", "MOIC", color="#8b5cf6"),
                        use_container_width=True)

    # Radar chart
    st.markdown('<div class="section-title">Score Profile Radar</div>', unsafe_allow_html=True)
    max_moic = max(r.moic for r in rois) or 1
    max_irr  = max(abs(r.irr_est_pct) for r in rois) or 1
    radar_labels = ["Org-AI-R", "V^R", "H^R", "MOIC (scaled)", "IRR (scaled)"]

    fig_radar = go.Figure()
    for r in rois:
        vals = [
            r.current_org_air,
            r.vr_score,
            r.hr_score,
            r.moic / max_moic * 100,
            abs(r.irr_est_pct) / max_irr * 100,
        ]
        fig_radar.add_trace(go.Scatterpolar(
            r=vals + [vals[0]],
            theta=radar_labels + [radar_labels[0]],
            fill="toself",
            name=r.ticker,
            opacity=0.6,
        ))
    fig_radar.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
        showlegend=True,
        title="Normalised Score Profile (MOIC & IRR scaled to 0–100)",
        height=420,
    )
    st.plotly_chart(fig_radar, use_container_width=True)
