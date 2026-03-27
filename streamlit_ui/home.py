import os
from dotenv import load_dotenv
import streamlit as st
import pandas as pd
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from streamlit_ui.utils.api_client import APIClient

load_dotenv()

# Page config
st.set_page_config(
    page_title="PE Org-AI-R Platform",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Modern Dark Theme Styling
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
            --shadow-glow-pink: 0 0 20px rgba(236, 72, 153, 0.3);
            --shadow-glow-cyan: 0 0 20px rgba(6, 182, 212, 0.3);
            --shadow-card: 0 8px 16px rgba(0, 0, 0, 0.4);
            --shadow-card-hover: 0 12px 24px rgba(0, 0, 0, 0.5);
        }

        /* Main App Background */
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

        /* Consistent spacing between sections */
        .element-container {
            margin-bottom: 0 !important;
        }

        /* Section spacing */
        .section-title + div[data-testid="column"] {
            margin-top: 0 !important;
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
            top: -50%;
            left: -50%;
            width: 200%;
            height: 200%;
            background: repeating-linear-gradient(
                45deg,
                transparent,
                transparent 10px,
                rgba(255, 255, 255, 0.03) 10px,
                rgba(255, 255, 255, 0.03) 20px
            );
            animation: shimmer 20s linear infinite;
        }

        @keyframes shimmer {
            0% { transform: translateX(-50%) translateY(-50%) rotate(0deg); }
            100% { transform: translateX(-50%) translateY(-50%) rotate(360deg); }
        }

        .hero-content {
            position: relative;
            z-index: 1;
        }

        .hero-title {
            color: white;
            font-size: 3rem;
            font-weight: 800;
            margin: 0 0 0.75rem 0;
            letter-spacing: -1px;
            text-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
            background: linear-gradient(to right, #ffffff, #f0f9ff);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
        }

        .hero-subtitle {
            color: rgba(255, 255, 255, 0.95);
            font-size: 1.15rem;
            font-weight: 400;
            margin: 0;
            line-height: 1.7;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
        }

        /* Modern Card Component */
        .modern-card {
            background: var(--card-bg);
            border-radius: 20px;
            padding: 1.75rem;
            box-shadow: var(--shadow-card);
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
            border: 1px solid rgba(255, 255, 255, 0.05);
            backdrop-filter: blur(10px);
            height: 100%;
        }

        .modern-card:hover {
            transform: translateY(-4px);
            box-shadow: var(--shadow-card-hover);
            border-color: rgba(192, 132, 252, 0.3);
        }

        /* Feature Cards */
        .feature-card {
            background: var(--card-bg);
            border-radius: 20px;
            padding: 2rem 1.5rem;
            box-shadow: var(--shadow-card);
            transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
            border: 1px solid rgba(255, 255, 255, 0.05);
            cursor: pointer;
            text-decoration: none;
            display: block;
            height: 100%;
            position: relative;
            overflow: hidden;
            backdrop-filter: blur(10px);
        }

        .feature-card::before {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            height: 4px;
            background: var(--gradient-purple);
            transform: scaleX(0);
            transition: transform 0.4s ease;
        }

        .feature-card::after {
            content: '';
            position: absolute;
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: linear-gradient(135deg, rgba(192, 132, 252, 0.05) 0%, rgba(6, 182, 212, 0.05) 100%);
            opacity: 0;
            transition: opacity 0.4s ease;
        }

        .feature-card:hover {
            transform: translateY(-8px);
            box-shadow: var(--shadow-glow);
            border-color: rgba(192, 132, 252, 0.5);
        }

        .feature-card:hover::before {
            transform: scaleX(1);
        }

        .feature-card:hover::after {
            opacity: 1;
        }

        .feature-icon {
            font-size: 2.75rem;
            margin-bottom: 1rem;
            display: block;
            position: relative;
            z-index: 1;
            filter: drop-shadow(0 0 8px rgba(192, 132, 252, 0.5));
        }

        .feature-title {
            color: var(--text-primary);
            font-size: 1.2rem;
            font-weight: 700;
            margin: 0 0 0.5rem 0;
            position: relative;
            z-index: 1;
        }

        .feature-description {
            color: var(--text-secondary);
            font-size: 0.9rem;
            line-height: 1.6;
            margin: 0;
            position: relative;
            z-index: 1;
        }

        /* Section Headers */
        .section-title {
            color: var(--text-primary);
            font-size: 1.85rem;
            font-weight: 800;
            margin: 3rem 0 1.5rem 0;
            display: flex;
            align-items: center;
            gap: 0.75rem;
        }

        .section-title::before {
            content: '';
            width: 5px;
            height: 32px;
            background: var(--gradient-purple);
            border-radius: 3px;
            box-shadow: var(--shadow-glow);
        }

        /* Metric Cards with Gradients */
        .metric-card {
            background: var(--gradient-purple);
            border-radius: 20px;
            padding: 2rem 1.75rem;
            box-shadow: var(--shadow-card);
            transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
            border: 1px solid rgba(255, 255, 255, 0.1);
            color: white;
            position: relative;
            overflow: hidden;
            height: 100%;
            display: flex;
            flex-direction: column;
            justify-content: center;
        }

        .metric-card::before {
            content: '';
            position: absolute;
            top: -50%;
            right: -50%;
            width: 200%;
            height: 200%;
            background: radial-gradient(circle, rgba(255, 255, 255, 0.1) 0%, transparent 70%);
            opacity: 0;
            transition: opacity 0.4s ease;
        }

        .metric-card:hover {
            transform: translateY(-6px) scale(1.02);
            box-shadow: var(--shadow-glow);
        }

        .metric-card:hover::before {
            opacity: 1;
        }

        .metric-label {
            font-size: 0.85rem;
            font-weight: 600;
            opacity: 0.95;
            text-transform: uppercase;
            letter-spacing: 1px;
            margin-bottom: 0.75rem;
            position: relative;
            z-index: 1;
        }

        .metric-value {
            font-size: 2.5rem;
            font-weight: 800;
            margin: 0;
            position: relative;
            z-index: 1;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
        }

        /* Status Badge */
        .status-badge {
            display: inline-flex;
            align-items: center;
            gap: 0.5rem;
            padding: 0.6rem 1.25rem;
            border-radius: 50px;
            font-size: 0.875rem;
            font-weight: 700;
            background: rgba(16, 185, 129, 0.15);
            color: var(--accent-emerald);
            border: 1.5px solid rgba(16, 185, 129, 0.3);
            box-shadow: 0 0 12px rgba(16, 185, 129, 0.2);
        }

        .status-badge.offline {
            background: rgba(239, 68, 68, 0.15);
            color: #ef4444;
            border: 1.5px solid rgba(239, 68, 68, 0.3);
            box-shadow: 0 0 12px rgba(239, 68, 68, 0.2);
        }

        .status-dot {
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: currentColor;
            animation: pulse 2s infinite;
            box-shadow: 0 0 8px currentColor;
        }

        @keyframes pulse {
            0%, 100% {
                opacity: 1;
                transform: scale(1);
            }
            50% {
                opacity: 0.7;
                transform: scale(1.1);
            }
        }

        /* Sidebar Styling */
        [data-testid="stSidebar"] {
            background: var(--bg-secondary);
            border-right: 1px solid rgba(255, 255, 255, 0.05);
        }

        [data-testid="stSidebar"] .element-container {
            padding: 0.5rem 1rem;
        }

        /* Sidebar Title */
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
            top: 0;
            left: 0;
            right: 0;
            bottom: 0;
            background: linear-gradient(45deg, transparent 30%, rgba(255, 255, 255, 0.1) 50%, transparent 70%);
            animation: shine 3s infinite;
        }

        @keyframes shine {
            0%, 100% { transform: translateX(-100%); }
            50% { transform: translateX(100%); }
        }

        .sidebar-title h2 {
            margin: 0;
            font-size: 1.65rem;
            font-weight: 800;
            color: white;
            position: relative;
            z-index: 1;
            text-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
        }

        .sidebar-title p {
            margin: 0.5rem 0 0 0;
            font-size: 0.85rem;
            opacity: 0.95;
            color: rgba(255, 255, 255, 0.95);
            position: relative;
            z-index: 1;
        }

        /* Sidebar Stats */
        .sidebar-stat {
            background: var(--card-bg);
            border-radius: 16px;
            padding: 1.25rem;
            margin: 0.75rem 0;
            box-shadow: var(--shadow-card);
            border: 1px solid rgba(255, 255, 255, 0.05);
            transition: all 0.3s ease;
        }

        .sidebar-stat:hover {
            transform: translateX(4px);
            border-color: rgba(192, 132, 252, 0.3);
        }

        /* Text styling */
        h1, h2, h3, h4, h5, h6 {
            color: var(--text-primary) !important;
        }

        p, span, div {
            color: var(--text-secondary);
        }

        /* DataFrames */
        .dataframe {
            border-radius: 16px !important;
            overflow: hidden !important;
            box-shadow: var(--shadow-card);
            background: var(--card-bg) !important;
            border: 1px solid rgba(255, 255, 255, 0.05) !important;
        }

        /* Streamlit metric override */
        [data-testid="stMetricValue"] {
            color: var(--text-primary) !important;
        }

        [data-testid="stMetricLabel"] {
            color: var(--text-secondary) !important;
        }

        /* Info/Warning/Success boxes */
        .stAlert {
            border-radius: 16px;
            border: none;
            box-shadow: var(--shadow-card);
            background: var(--card-bg) !important;
            border: 1px solid rgba(255, 255, 255, 0.05);
        }

        /* Code blocks */
        code {
            background: var(--bg-tertiary) !important;
            color: var(--accent-cyan) !important;
            padding: 0.2rem 0.5rem;
            border-radius: 6px;
            font-size: 0.9em;
            border: 1px solid rgba(6, 182, 212, 0.2);
        }

        /* Buttons */
        .stButton > button {
            border-radius: 12px;
            font-weight: 700;
            background: var(--gradient-purple);
            color: white;
            border: none;
            padding: 0.65rem 1.75rem;
            transition: all 0.3s ease;
            box-shadow: var(--shadow-card);
        }

        .stButton > button:hover {
            transform: translateY(-3px);
            box-shadow: var(--shadow-glow);
        }

        /* Caption text */
        .stCaption {
            color: var(--text-muted) !important;
        }

        /* Links */
        a {
            color: var(--accent-cyan);
            text-decoration: none;
            transition: all 0.2s ease;
        }

        a:hover {
            color: var(--accent-purple);
        }

        /* Style page links as action buttons */
        .stPageLink > a {
            background: var(--gradient-purple) !important;
            border-radius: 10px !important;
            padding: 0.65rem 1.25rem !important;
            box-shadow: var(--shadow-card) !important;
            transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1) !important;
            border: 1px solid rgba(255, 255, 255, 0.1) !important;
            text-decoration: none !important;
            display: inline-block !important;
            color: white !important;
            font-size: 0.9rem !important;
            font-weight: 600 !important;
            text-align: center !important;
            margin-top: 1rem !important;
        }

        .stPageLink > a:hover {
            transform: translateY(-2px) !important;
            box-shadow: var(--shadow-glow) !important;
            background: linear-gradient(135deg, #a78bfa 0%, #a855f7 100%) !important;
        }

        /* Caption styling under page links */
        .stPageLink + .stCaption {
            color: var(--text-muted) !important;
            font-size: 0.85rem !important;
            line-height: 1.5 !important;
            margin-top: 0.75rem !important;
            padding: 0 0.25rem !important;
        }

        /* Column alignment - ensure equal heights */
        [data-testid="column"] {
            display: flex !important;
            flex-direction: column !important;
        }

        [data-testid="column"] > div {
            display: flex !important;
            flex-direction: column !important;
        }

        /* Markdown text */
        .stMarkdown {
            color: var(--text-secondary);
        }

        /* Strong/bold text */
        strong {
            color: var(--text-primary);
        }

        /* Remove default streamlit branding colors */
        .stApp header {
            background: transparent !important;
        }
    </style>
""", unsafe_allow_html=True)

# API Configuration
DEFAULT_API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000/api/v1")

# Initialize session state
st.session_state.api_base = DEFAULT_API_BASE

# Initialize API client
api = APIClient()

# Sidebar
with st.sidebar:
    st.markdown("""
        <div class="sidebar-title">
            <h2>📊 PE Org-AI-R</h2>
            <p>AI Readiness Assessment Platform</p>
        </div>
    """, unsafe_allow_html=True)

    st.markdown("### 📈 Quick Stats")

    # Health check
    health = api.health_check()
    if health.get("status") == "healthy":
        st.markdown("""
            <div class="sidebar-stat">
                <div class="status-badge">
                    <span class="status-dot"></span>
                    <span>API Connected</span>
                </div>
            </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown("""
            <div class="sidebar-stat">
                <div class="status-badge offline">
                    <span class="status-dot"></span>
                    <span>API Offline</span>
                </div>
            </div>
        """, unsafe_allow_html=True)

    # Company count
    try:
        companies = api.get_companies(page=1, page_size=1)
        if companies and "total" in companies:
            st.markdown(f"""
                <div class="sidebar-stat">
                    <div style="font-size: 0.75rem; color: var(--text-muted); margin-bottom: 0.5rem; text-transform: uppercase; letter-spacing: 0.5px; font-weight: 600;">Total Companies</div>
                    <div style="font-size: 2rem; font-weight: 800; background: var(--gradient-purple); -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text;">{companies["total"]}</div>
                </div>
            """, unsafe_allow_html=True)
        else:
            st.info("No company data available")
    except:
        st.info("No company data available")

# ── HITL Approval Banner ──────────────────────────────────────────────────────

def _hitl_redis():
    """Return a Redis client using REDIS_URL env var."""
    import json as _json
    import os
    import redis as _redis
    return _redis.from_url(
        os.environ.get("REDIS_URL", "redis://redis:6379"),
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    ), _json


def _render_hitl_banner() -> None:
    """
    Scan Redis for pending HITL approvals and render an approval banner.
    Writes the human decision back to Redis so the workflow can resume.
    Auto-refreshes every 5 s while at least one approval is pending.
    """
    import time
    try:
        r, _json = _hitl_redis()
        pending_keys = list(r.scan_iter(match="hitl:pending:*"))
    except Exception:
        return  # Redis unreachable — skip silently

    if not pending_keys:
        return

    for key in pending_keys:
        raw = r.get(key)
        if not raw:
            continue
        data       = _json.loads(raw)
        company_id = data.get("company_id", key.split(":")[-1])
        reason     = data.get("reason", "Score outside normal range")
        ts         = data.get("timestamp", "")[:19].replace("T", " ")

        st.markdown(f"""
            <div style="
                background: linear-gradient(135deg,
                    rgba(234,179,8,0.12) 0%, rgba(239,68,68,0.12) 100%);
                border: 1.5px solid rgba(234,179,8,0.45);
                border-radius: 16px; padding: 1.25rem 1.5rem; margin-bottom: 1rem;">
                <div style="display:flex; align-items:center; gap:0.75rem; margin-bottom:0.6rem;">
                    <span style="font-size:1.4rem;">⚠️</span>
                    <span style="color:#eab308; font-size:1.05rem; font-weight:800;
                                 letter-spacing:-0.3px;">
                        HITL Approval Required — {company_id}
                    </span>
                    <span style="color:#64748b; font-size:0.78rem; margin-left:auto;">{ts} UTC</span>
                </div>
                <p style="color:#cbd5e1; margin:0; font-size:0.88rem; line-height:1.6;">
                    <strong style="color:#f1f5f9;">Reason:</strong> {reason}
                </p>
            </div>
        """, unsafe_allow_html=True)

        col_approve, col_reject, _ = st.columns([1, 1, 5])
        with col_approve:
            if st.button("✅ Approve", key=f"hitl_approve_{company_id}",
                         type="primary", use_container_width=True):
                r.setex(f"hitl:decision:{company_id}", 360, _json.dumps({
                    "decision":   "approved",
                    "decided_by": "human_ui",
                    "decided_at": datetime.now().isoformat(),
                }))
                r.delete(key)
                st.rerun()
        with col_reject:
            if st.button("❌ Reject", key=f"hitl_reject_{company_id}",
                         use_container_width=True):
                r.setex(f"hitl:decision:{company_id}", 360, _json.dumps({
                    "decision":   "rejected",
                    "decided_by": "human_ui",
                    "decided_at": datetime.now().isoformat(),
                }))
                r.delete(key)
                st.rerun()

    # Auto-refresh every 5 s while approvals are pending so the banner
    # appears as soon as a new HITL is triggered without a manual reload.
    time.sleep(5)
    st.rerun()


# Hero Section
st.markdown("""
    <div class="hero-section">
        <div class="hero-content">
            <h1 class="hero-title">PE Org-AI-R Platform</h1>
            <p class="hero-subtitle">Private Equity AI Readiness Assessment & Investment Intelligence — Empowering data-driven investment decisions through comprehensive signal analysis and evidence-based scoring</p>
        </div>
    </div>
""", unsafe_allow_html=True)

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

# Portfolio Overview - Modern Metric Cards
st.markdown('<div class="section-title">Portfolio Overview</div>', unsafe_allow_html=True)

col1, col2, col3 = st.columns(3, gap="medium")

with col1:
    st.markdown(f"""
        <div class="metric-card">
            <div class="metric-label">Companies Tracked</div>
            <div class="metric-value">{metrics["total_companies"]}</div>
        </div>
    """, unsafe_allow_html=True)

with col2:
    st.markdown(f"""
        <div class="metric-card" style="background: var(--gradient-pink);">
            <div class="metric-label">Signals Collected</div>
            <div class="metric-value">{metrics['total_signals']:,}</div>
        </div>
    """, unsafe_allow_html=True)

with col3:
    st.markdown(f"""
        <div class="metric-card" style="background: var(--gradient-cyan);">
            <div class="metric-label">Avg AI Readiness</div>
            <div class="metric-value">{metrics['avg_readiness']:.1f}</div>
        </div>
    """, unsafe_allow_html=True)

# Recent Activity


@st.cache_data(ttl=60)
def fetch_recent_activity():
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
                            "Timestamp": signal.get("signal_date", "N/A"),
                            "Company": f"{company['name']} ({company['ticker']})",
                            "Action": f"{signal.get('category', 'Unknown')} signals collected",
                            "Status": signal.get("status", "Success"),
                            "Score": round(signal.get("normalized_score", 0), 1)
                        })
                except:
                    continue
    except:
        pass
    return activities

# Recent Activity
st.markdown('<div class="section-title">Recent Activity</div>', unsafe_allow_html=True)

activities = fetch_recent_activity()

if activities:
    df = pd.DataFrame(activities)
    styled = df.style.set_properties(**{
        'background-color': '#1e293b',
        'color': '#cbd5e1',
        'border-color': '#334155'
    }).set_table_styles([
        {'selector': 'thead th', 'props': [
            ('background-color', '#334155'),
            ('color', '#c084fc'),
            ('font-weight', '700'),
            ('font-size', '0.85rem'),
            ('text-transform', 'uppercase'),
            ('letter-spacing', '0.05em'),
            ('border', 'none'),
            ('padding', '0.75rem 1rem'),
        ]},
        {'selector': 'tbody tr:hover', 'props': [
            ('background-color', '#334155'),
        ]},
        {'selector': 'tbody td', 'props': [
            ('padding', '0.65rem 1rem'),
            ('border-bottom', '1px solid #334155'),
        ]},
        {'selector': '', 'props': [
            ('border-radius', '16px'),
            ('overflow', 'hidden'),
            ('width', '100%'),
        ]},
    ]).applymap(
        lambda v: 'color: #10b981; font-weight: 700;' if v == 'Success' else '',
        subset=['Status']
    ).applymap(
        lambda v: 'color: #06b6d4; font-weight: 600;' if isinstance(v, float) and v > 50 
                  else ('color: #f59e0b;' if isinstance(v, float) else ''),
        subset=['Score']
    )
    st.dataframe(styled, use_container_width=True, hide_index=True)
else:
    st.info("No recent activity. Run the Collection Dashboard to start gathering signals.")
# Portfolio Management & IC Tools
st.markdown('<div class="section-title">Portfolio Management & IC Tools</div>', unsafe_allow_html=True)

col1, col2, col3 = st.columns(3, gap="medium")

with col1:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.75rem 0; font-size: 1.15rem; font-weight: 700; display: flex; align-items: center; gap: 0.5rem;">
                <span style="font-size: 1.5rem;">📊</span> Portfolio Dashboard
            </h4>
            <p style="color: var(--text-muted); font-size: 0.9rem; line-height: 1.6; margin: 0;">
                IC meeting view with Fund-AI-R, company trends, and historical analysis
            </p>
        </div>
    """, unsafe_allow_html=True)
    st.page_link("pages/portfolio_dashboard.py", label="Open Dashboard →", use_container_width=True)

with col2:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.75rem 0; font-size: 1.15rem; font-weight: 700; display: flex; align-items: center; gap: 0.5rem;">
                <span style="font-size: 1.5rem;">📋</span> IC Preparation
            </h4>
            <p style="color: var(--text-muted); font-size: 0.9rem; line-height: 1.6; margin: 0;">
                Full IC meeting package with justifications across all 7 dimensions
            </p>
        </div>
    """, unsafe_allow_html=True)
    st.page_link("pages/ic_prep.py", label="Open IC Prep →", use_container_width=True)

with col3:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.75rem 0; font-size: 1.15rem; font-weight: 700; display: flex; align-items: center; gap: 0.5rem;">
                <span style="font-size: 1.5rem;">📝</span> Investment Memo
            </h4>
            <p style="color: var(--text-muted); font-size: 0.9rem; line-height: 1.6; margin: 0;">
                Generate PE-style investment memos with AI analysis
            </p>
        </div>
    """, unsafe_allow_html=True)
    st.page_link("pages/scoring_memo.py", label="Open Memo Generator →", use_container_width=True)

# CS5 — Agentic Due Diligence
st.markdown('<div class="section-title">🤖 CS5 — Agentic Due Diligence</div>', unsafe_allow_html=True)

ag_col1, ag_col2, ag_col3 = st.columns(3, gap="medium")

with ag_col1:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.75rem 0; font-size: 1.15rem; font-weight: 700; display: flex; align-items: center; gap: 0.5rem;">
                <span style="font-size: 1.5rem;">📊</span> Portfolio Dashboard
            </h4>
            <p style="color: var(--text-muted); font-size: 0.9rem; line-height: 1.6; margin: 0;">
                Fund-AI-R view, company trends, LP letter & IC memo downloads
            </p>
        </div>
    """, unsafe_allow_html=True)
    st.page_link("pages/portfolio_dashboard.py", label="Open Dashboard →", use_container_width=True)

with ag_col2:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.75rem 0; font-size: 1.15rem; font-weight: 700; display: flex; align-items: center; gap: 0.5rem;">
                <span style="font-size: 1.5rem;">📄</span> SEC Evidence Collector
            </h4>
            <p style="color: var(--text-muted); font-size: 0.9rem; line-height: 1.6; margin: 0;">
                Download SEC filings via Airflow pipeline into S3 + Snowflake
            </p>
        </div>
    """, unsafe_allow_html=True)
    st.page_link("pages/streamlit_app.py", label="Open Collector →", use_container_width=True)

with ag_col3:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 0.75rem 0; font-size: 1.15rem; font-weight: 700; display: flex; align-items: center; gap: 0.5rem;">
                <span style="font-size: 1.5rem;">📝</span> Analyst Notes
            </h4>
            <p style="color: var(--text-muted); font-size: 0.9rem; line-height: 1.6; margin: 0;">
                Submit DD findings, interviews, and data room summaries
            </p>
        </div>
    """, unsafe_allow_html=True)
    st.page_link("pages/analyst_notes.py", label="Open Notes →", use_container_width=True)

# MCP Server
st.markdown('<div class="section-title">🔌 MCP Server</div>', unsafe_allow_html=True)

mcp_col1, mcp_col2 = st.columns(2, gap="medium")

with mcp_col1:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 1rem 0; font-size: 1.2rem; font-weight: 700;">MCP Server: <code style="color: var(--accent-cyan);">pe-org-air</code></h4>
            <p style="color: var(--text-secondary); margin: 0.5rem 0; font-size: 0.95rem;">
                <strong style="color: var(--accent-purple);">9 tools</strong> · <strong style="color: var(--accent-pink);">2 resources</strong> · <strong style="color: var(--accent-cyan);">4 prompts</strong>
            </p>
            <p style="color: var(--text-muted); font-size: 0.85rem; line-height: 1.6; margin-top: 1.25rem;">
                <strong style="color: var(--text-secondary);">Tools:</strong> get_portfolio, get_company, get_assessment, get_evidence,
                get_justification, get_dimension_scores, project_ebitda_impact,
                run_gap_analysis, get_portfolio_summary
            </p>
        </div>
    """, unsafe_allow_html=True)

with mcp_col2:
    st.markdown("""
        <div class="modern-card">
            <h4 style="color: var(--text-primary); margin: 0 0 1rem 0; font-size: 1.2rem; font-weight: 700;">Resources & Prompts</h4>
            <p style="color: var(--text-muted); font-size: 0.85rem; line-height: 1.6; margin: 0.5rem 0;">
                <strong style="color: var(--text-secondary);">Resources:</strong> resource://rubric · resource://portfolio
            </p>
            <p style="color: var(--text-muted); font-size: 0.85rem; line-height: 1.6; margin: 0.5rem 0;">
                <strong style="color: var(--text-secondary);">Prompts:</strong> due_diligence_report, value_creation_plan,
                portfolio_review, executive_briefing
            </p>
            <p style="color: var(--text-muted); font-size: 0.85rem; margin-top: 1.25rem;">
                <strong style="color: var(--text-secondary);">Start server:</strong> <code>poetry run python -m mcp.server</code>
            </p>
        </div>
    """, unsafe_allow_html=True)

# System Status
st.markdown('<div class="section-title">System Status</div>', unsafe_allow_html=True)

col1, col2 = st.columns(2, gap="medium")

with col1:
    with st.container(border=True):
        st.markdown("#### 🔌 API Status")
        health = api.health_check()
        api_status = health.get("status", "offline")
        
        if api_status in ("healthy", "degraded"):
            st.success("● API Connected")
            deps = health.get("dependencies", {})
            if deps:
                for dep, dep_status in deps.items():
                    icon = "✅" if dep_status == "healthy" else "⚠️"
                    st.write(f"{icon} **{dep.title()}:** {dep_status}")
        else:
            st.error("● API Offline")
        
        st.caption(f"Endpoint: `{st.session_state.api_base}`")

with col2:
    with st.container(border=True):
        st.markdown("#### 🗄️ Database Status")
        deps = health.get("dependencies", {})
        
        if deps.get("snowflake") == "healthy":
            st.success("● Database Operational")
            st.write("Snowflake connection active and operational")
        elif api_status in ("healthy", "degraded"):
            st.warning("● Database Issues")
            st.write("Database connection issues detected")
        else:
            st.error("● Database Unavailable")
            st.write("Cannot connect to database — start FastAPI first")