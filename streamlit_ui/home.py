import os
from dotenv import load_dotenv
import streamlit as st
import pandas as pd
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from streamlit_ui.utils.api_client import APIClient
from streamlit_ui.utils.theme import apply_page_theme, page_header, section_header

load_dotenv()

# Page config
st.set_page_config(
    page_title="PE Org-AI-R Platform",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Apply theme
apply_page_theme()
page_header("PE Org-AI-R Platform", "Private Equity AI Readiness Assessment & Investment Intelligence")

# API Configuration
DEFAULT_API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000/api/v1")

# Initialize session state
st.session_state.api_base = DEFAULT_API_BASE

# Initialize API client
api = APIClient()

# Sidebar
with st.sidebar:
    st.title("PE Org-AI-R")
    st.caption("AI Readiness Assessment Platform")
    
    st.divider()

    # Quick stats from real API
    st.markdown("### Quick Stats")
    
    # Health check
    health = api.health_check()
    if health.get("status") == "healthy":
        st.success("API Connected")
    else:
        st.error("API Offline")
    
    # Company count
    try:
        companies = api.get_companies(page=1, page_size=1)
        if companies and "total" in companies:
            st.metric("Companies", companies["total"])
        else:
            st.metric("Companies", "N/A")
    except:
        st.metric("Companies", "N/A")
    
    st.divider()

# Main content
st.markdown("""
### Platform Overview
This platform helps private equity firms assess the AI readiness of portfolio companies
through comprehensive signal collection, analysis, and evidence-based scoring.
""")



# Fetch real metrics
@st.cache_data(ttl=300)
def fetch_dashboard_metrics():
    """Fetch real metrics from API"""
    metrics = {
        "total_companies": 0,
        "total_signals": 0,
        "avg_readiness": 0.0,
        "last_updated": "N/A"
    }
    
    try:
        # Get companies
        companies = api.get_companies(page_size=100)
        if companies and "items" in companies:
            metrics["total_companies"] = len(companies["items"])
            
            # Get signal summaries for all companies
            total_signals = 0
            total_composite = 0.0
            companies_with_signals = 0
            
            for company in companies["items"]:
                try:
                    summary = api.get_signal_summary(company["id"])
                    if summary:
                        total_signals += summary.get("signal_count", 0)
                        composite = summary.get("composite_score", 0.0)
                        if composite > 0:
                            total_composite += composite
                            companies_with_signals += 1
                        metrics["last_updated"] = summary.get("last_updated", "N/A")
                except:
                    continue
            
            metrics["total_signals"] = total_signals
            if companies_with_signals > 0:
                metrics["avg_readiness"] = total_composite / companies_with_signals
    
    except Exception as e:
        st.error(f"Error fetching metrics: {str(e)}")
    
    return metrics

metrics = fetch_dashboard_metrics()

# Quick metrics
section_header("Portfolio Overview")

col1, col2, col3 = st.columns(3)

with col1:
    st.metric(
        label="Companies Tracked",
        value=metrics["total_companies"],
        delta=None
    )

with col2:
    st.metric(
        label="Signals Collected",
        value=f"{metrics['total_signals']:,}",
        delta=None
    )

with col3:
    st.metric(
        label="Avg AI Readiness",
        value=f"{metrics['avg_readiness']:.1f}",
        delta=None
    )



section_header("Recent Activity")

@st.cache_data(ttl=60)
def fetch_recent_activity():
    """Fetch recent signals across all companies"""
    activities = []
    
    try:
        companies = api.get_companies(page_size=10)
        if companies and "items" in companies:
            for company in companies["items"][:5]:
                try:
                    signals = api.get_company_signals(company["id"], page_size=1)
                    if signals and "items" in signals and signals["items"]:
                        signal = signals["items"][0]
                        activities.append({
                            "timestamp": signal.get("signal_date", "N/A"),
                            "company": f"{company['name']} ({company['ticker']})",
                            "action": f"{signal.get('category', 'Unknown')} signals collected",
                            "status": "Success",
                            "score": f"{signal.get('normalized_score', 0):.1f}"
                        })
                except:
                    continue
    except:
        pass
    
    return activities

activities = fetch_recent_activity()

if activities:
    df = pd.DataFrame(activities)
    st.dataframe(df, use_container_width=True, hide_index=True)
else:
    st.info("No recent activity. Run the Collection Dashboard to start gathering signals.")



section_header("Portfolio Management & IC Tools")

# Portfolio dashboard and IC prep tools
col1, col2, col3 = st.columns(3)

with col1:
    st.page_link("pages/portfolio_dashboard.py",
                 label="📊 Portfolio Dashboard",
                 use_container_width=True)
    st.caption("**NEW** - IC meeting view with Fund-AI-R, company trends, and historical analysis")

with col2:
    st.page_link("pages/ic_prep.py",
                 label="📋 IC Preparation",
                 use_container_width=True)
    st.caption("Full IC meeting package with justifications across all 7 dimensions")

with col3:
    st.page_link("pages/scoring_memo.py",
                 label="📝 Investment Memo",
                 use_container_width=True)
    st.caption("Generate PE-style investment memos with AI analysis")


# ── CS5 — Agentic Due Diligence ───────────────────────────────────────────────

section_header("🤖 CS5 — Agentic Due Diligence")

ag_col1, ag_col2, ag_col3 = st.columns(3)

with ag_col1:
    st.page_link("pages/portfolio_dashboard.py",
                 label="📊 Portfolio Dashboard",
                 use_container_width=True)
    st.caption("Fund-AI-R view, company trends, LP letter & IC memo downloads")

with ag_col2:
    st.page_link("pages/streamlit_app.py",
                 label="📄 SEC Evidence Collector",
                 use_container_width=True)
    st.caption("Download SEC filings via Airflow pipeline into S3 + Snowflake")

with ag_col3:
    st.page_link("pages/analyst_notes.py",
                 label="📝 Analyst Notes",
                 use_container_width=True)
    st.caption("Submit DD findings, interviews, and data room summaries")


# ── MCP Server ────────────────────────────────────────────────────────────────

section_header("🔌 MCP Server")

mcp_col1, mcp_col2 = st.columns(2)

with mcp_col1:
    st.info("**MCP Server:** `pe-org-air`")
    st.caption("9 tools · 2 resources · 4 prompts")
    st.caption(
        "Tools: `get_portfolio`, `get_company`, `get_assessment`, `get_evidence`, "
        "`get_justification`, `get_dimension_scores`, `project_ebitda_impact`, "
        "`run_gap_analysis`, `get_portfolio_summary`"
    )

with mcp_col2:
    st.caption("**Resources:** `resource://rubric` · `resource://portfolio`")
    st.caption(
        "**Prompts:** `due_diligence_report`, `value_creation_plan`, "
        "`portfolio_review`, `executive_briefing`"
    )
    st.caption("**Start server:** `poetry run python -m mcp.server`")


# ── System Status ─────────────────────────────────────────────────────────────

section_header("System Status")

col1, col2 = st.columns(2)

with col1:
    health = api.health_check()
    api_status = health.get("status", "offline")
    if api_status in ("healthy", "degraded"):
        st.success("**API Status:** Connected")

        # Show dependency status
        deps = health.get("dependencies", {})
        if deps:
            st.caption("**Dependencies:**")
            for dep, dep_status in deps.items():
                status_icon = "●" if dep_status == "healthy" else "○"
                st.caption(f"  {status_icon} {dep.title()}: {dep_status}")
    else:
        st.error("**API Status:** Offline")

    st.caption(f"Endpoint: {st.session_state.api_base}")

with col2:
    # Database info
    deps = health.get("dependencies", {})
    if deps.get("snowflake") == "healthy":
        st.success("**Database:** Operational")
        st.caption("Snowflake connection active")
    elif api_status in ("healthy", "degraded"):
        st.warning("**Database:** Issues detected")
    else:
        st.error("**Database:** Cannot connect")