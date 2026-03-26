"""
streamlit_ui/pages/observability.py

Agent Observability Dashboard — Live Prometheus Metrics

Fetches from GET /metrics on the FastAPI backend, parses the Prometheus
text format, and renders interactive charts for every tracked metric:
  - Workflow throughput (started / completed / failed)
  - Agent invocations, latency (histogram), and errors
  - Active agents (gauge)
  - Token consumption per agent
  - MCP tool call counts and latency
  - HITL approval events
  - CS1–CS4 backend service calls
"""

import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# ── Page config ───────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Observability | PE Org-AI-R",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Theme CSS (mirrors home.py exactly) ───────────────────────────────────────

st.markdown("""
<style>
    /* ── Exact home.py Dark Theme ─────────────────────────────────────────── */
    :root {
        --bg-primary: #0f172a;
        --bg-secondary: #1e293b;
        --bg-tertiary: #334155;
        --card-bg: #1e293b;
        --card-hover: #334155;

        --gradient-purple:  linear-gradient(135deg, #c084fc 0%, #8b5cf6 100%);
        --gradient-pink:    linear-gradient(135deg, #ec4899 0%, #be185d 100%);
        --gradient-cyan:    linear-gradient(135deg, #06b6d4 0%, #0891b2 100%);
        --gradient-emerald: linear-gradient(135deg, #10b981 0%, #059669 100%);
        --gradient-yellow:  linear-gradient(135deg, #eab308 0%, #ca8a04 100%);
        --gradient-red:     linear-gradient(135deg, #ef4444 0%, #b91c1c 100%);
        --gradient-hero:    linear-gradient(135deg, #8b5cf6 0%, #ec4899 50%, #06b6d4 100%);

        --text-primary:   #f1f5f9;
        --text-secondary: #cbd5e1;
        --text-muted:     #94a3b8;

        --accent-purple:  #c084fc;
        --accent-pink:    #ec4899;
        --accent-cyan:    #06b6d4;
        --accent-emerald: #10b981;

        --shadow-glow:      0 0 20px rgba(192, 132, 252, 0.3);
        --shadow-glow-pink: 0 0 20px rgba(236, 72, 153, 0.3);
        --shadow-glow-cyan: 0 0 20px rgba(6, 182, 212, 0.3);
        --shadow-card:      0 8px 16px rgba(0, 0, 0, 0.4);
        --shadow-card-hover:0 12px 24px rgba(0, 0, 0, 0.5);
    }

    .stApp {
        background: var(--bg-primary);
        background-image:
            radial-gradient(at 0%   0%,   rgba(139, 92, 246, 0.1) 0px, transparent 50%),
            radial-gradient(at 100% 0%,   rgba(236, 72, 153, 0.1) 0px, transparent 50%),
            radial-gradient(at 100% 100%, rgba(6, 182, 212,  0.1) 0px, transparent 50%),
            radial-gradient(at 0%   100%, rgba(139, 92, 246, 0.1) 0px, transparent 50%);
    }

    .main .block-container {
        padding: 1.5rem 2rem 3rem 2rem;
        max-width: 1400px;
    }

    .element-container { margin-bottom: 0 !important; }
    .section-title + div[data-testid="column"] { margin-top: 0 !important; }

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
            rgba(255, 255, 255, 0.03) 10px, rgba(255, 255, 255, 0.03) 20px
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
        text-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
        background: linear-gradient(to right, #ffffff, #f0f9ff);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent;
        background-clip: text;
    }
    .hero-subtitle {
        color: rgba(255, 255, 255, 0.95); font-size: 1.15rem;
        font-weight: 400; margin: 0; line-height: 1.7;
        text-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
    }

    /* Modern card */
    .modern-card {
        background: var(--card-bg); border-radius: 20px;
        padding: 1.75rem; box-shadow: var(--shadow-card);
        transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
        border: 1px solid rgba(255, 255, 255, 0.05);
        backdrop-filter: blur(10px); height: 100%;
    }
    .modern-card:hover {
        transform: translateY(-4px); box-shadow: var(--shadow-card-hover);
        border-color: rgba(192, 132, 252, 0.3);
    }

    /* Section titles */
    .section-title {
        color: var(--text-primary); font-size: 1.85rem; font-weight: 800;
        margin: 3rem 0 1.5rem 0;
        display: flex; align-items: center; gap: 0.75rem;
    }
    .section-title::before {
        content: ''; width: 5px; height: 32px;
        background: var(--gradient-purple);
        border-radius: 3px; box-shadow: var(--shadow-glow);
    }

    /* Metric cards — base matches home.py */
    .metric-card {
        background: var(--gradient-purple);
        border-radius: 20px; padding: 2rem 1.75rem;
        box-shadow: var(--shadow-card);
        transition: all 0.4s cubic-bezier(0.4, 0, 0.2, 1);
        border: 1px solid rgba(255, 255, 255, 0.1);
        color: white; position: relative; overflow: hidden;
        height: 100%; display: flex; flex-direction: column; justify-content: center;
    }
    .metric-card::before {
        content: '';
        position: absolute; top: -50%; right: -50%;
        width: 200%; height: 200%;
        background: radial-gradient(circle, rgba(255, 255, 255, 0.1) 0%, transparent 70%);
        opacity: 0; transition: opacity 0.4s ease;
    }
    .metric-card:hover { transform: translateY(-6px) scale(1.02); box-shadow: var(--shadow-glow); }
    .metric-card:hover::before { opacity: 1; }

    /* Color variants (observability-specific) */
    .metric-card.purple  { background: var(--gradient-purple);  box-shadow: var(--shadow-glow); }
    .metric-card.pink    { background: var(--gradient-pink);    box-shadow: var(--shadow-glow-pink); }
    .metric-card.cyan    { background: var(--gradient-cyan);    box-shadow: var(--shadow-glow-cyan); }
    .metric-card.emerald { background: var(--gradient-emerald); box-shadow: 0 0 20px rgba(16,185,129,0.3); }
    .metric-card.yellow  { background: var(--gradient-yellow);  box-shadow: 0 0 20px rgba(234,179,8,0.3); }
    .metric-card.red     { background: var(--gradient-red);     box-shadow: 0 0 20px rgba(239,68,68,0.3); }

    .metric-label {
        font-size: 0.85rem; font-weight: 600; opacity: 0.95;
        text-transform: uppercase; letter-spacing: 1px;
        margin-bottom: 0.75rem; position: relative; z-index: 1;
    }
    .metric-value {
        font-size: 2.5rem; font-weight: 800; margin: 0;
        position: relative; z-index: 1;
        text-shadow: 0 2px 8px rgba(0, 0, 0, 0.2);
    }
    .metric-sub { font-size: 0.82rem; opacity: 0.85; margin-top: 0.4rem; position: relative; z-index: 1; }

    /* Status badge */
    .status-badge {
        display: inline-flex; align-items: center; gap: 0.5rem;
        padding: 0.6rem 1.25rem; border-radius: 50px;
        font-size: 0.875rem; font-weight: 700;
        background: rgba(16, 185, 129, 0.15); color: var(--accent-emerald);
        border: 1.5px solid rgba(16, 185, 129, 0.3);
        box-shadow: 0 0 12px rgba(16, 185, 129, 0.2);
    }
    .status-badge.offline {
        background: rgba(239, 68, 68, 0.15); color: #ef4444;
        border: 1.5px solid rgba(239, 68, 68, 0.3);
        box-shadow: 0 0 12px rgba(239, 68, 68, 0.2);
    }
    .status-dot {
        width: 8px; height: 8px; border-radius: 50%;
        background: currentColor; animation: pulse 2s infinite;
        box-shadow: 0 0 8px currentColor;
    }
    @keyframes pulse {
        0%, 100% { opacity: 1; transform: scale(1); }
        50%       { opacity: 0.7; transform: scale(1.1); }
    }

    /* Sidebar */
    [data-testid="stSidebar"] {
        background: var(--bg-secondary);
        border-right: 1px solid rgba(255, 255, 255, 0.05);
    }
    [data-testid="stSidebar"] .element-container { padding: 0.5rem 1rem; }

    .sidebar-title {
        background: var(--gradient-hero); color: white;
        padding: 2rem 1.25rem; margin: -1rem -1rem 1.5rem -1rem;
        border-radius: 0; text-align: center;
        box-shadow: var(--shadow-glow);
        position: relative; overflow: hidden;
    }
    .sidebar-title::before {
        content: ''; position: absolute; top: 0; left: 0; right: 0; bottom: 0;
        background: linear-gradient(45deg, transparent 30%, rgba(255, 255, 255, 0.1) 50%, transparent 70%);
        animation: shine 3s infinite;
    }
    @keyframes shine {
        0%, 100% { transform: translateX(-100%); }
        50%       { transform: translateX(100%); }
    }
    .sidebar-title h2 {
        margin: 0; font-size: 1.65rem; font-weight: 800;
        color: white; position: relative; z-index: 1;
        text-shadow: 0 2px 8px rgba(0, 0, 0, 0.3);
    }
    .sidebar-title p {
        margin: 0.5rem 0 0 0; font-size: 0.85rem; opacity: 0.95;
        color: rgba(255, 255, 255, 0.95); position: relative; z-index: 1;
    }

    .sidebar-stat {
        background: var(--card-bg); border-radius: 16px;
        padding: 1.25rem; margin: 0.75rem 0;
        box-shadow: var(--shadow-card);
        border: 1px solid rgba(255, 255, 255, 0.05);
        transition: all 0.3s ease;
    }
    .sidebar-stat:hover { transform: translateX(4px); border-color: rgba(192, 132, 252, 0.3); }

    /* Global text */
    h1, h2, h3, h4, h5, h6 { color: var(--text-primary) !important; }
    p, span, div            { color: var(--text-secondary); }
    strong                  { color: var(--text-primary); }
    a                       { color: var(--accent-cyan); text-decoration: none; transition: all 0.2s ease; }
    a:hover                 { color: var(--accent-purple); }

    [data-testid="stMetricValue"] { color: var(--text-primary)   !important; }
    [data-testid="stMetricLabel"] { color: var(--text-secondary) !important; }

    .stCaption { color: var(--text-muted) !important; }
    .stMarkdown { color: var(--text-secondary); }

    .dataframe {
        border-radius: 16px !important; overflow: hidden !important;
        box-shadow: var(--shadow-card);
        background: var(--card-bg) !important;
        border: 1px solid rgba(255, 255, 255, 0.05) !important;
    }

    .stAlert {
        border-radius: 16px; border: none;
        box-shadow: var(--shadow-card);
        background: var(--card-bg) !important;
        border: 1px solid rgba(255, 255, 255, 0.05);
    }

    code {
        background: var(--bg-tertiary) !important; color: var(--accent-cyan) !important;
        padding: 0.2rem 0.5rem; border-radius: 6px; font-size: 0.9em;
        border: 1px solid rgba(6, 182, 212, 0.2);
    }

    .stButton > button {
        border-radius: 12px; font-weight: 700;
        background: var(--gradient-purple); color: white;
        border: none; padding: 0.65rem 1.75rem;
        transition: all 0.3s ease; box-shadow: var(--shadow-card);
    }
    .stButton > button:hover { transform: translateY(-3px); box-shadow: var(--shadow-glow); }

    .stApp header { background: transparent !important; }

    /* Dark HTML tables (observability-specific) */
    .dark-table { width: 100%; border-collapse: collapse; }
    .dark-table th {
        background: rgba(255, 255, 255, 0.06);
        color: var(--text-muted); font-size: 0.75rem; font-weight: 700;
        text-transform: uppercase; letter-spacing: 1px;
        padding: 0.75rem 1rem; text-align: left;
        border-bottom: 1px solid rgba(255, 255, 255, 0.08);
    }
    .dark-table td {
        color: var(--text-secondary); font-size: 0.85rem;
        padding: 0.65rem 1rem;
        border-bottom: 1px solid rgba(255, 255, 255, 0.04);
    }
    .dark-table tr:last-child td { border-bottom: none; }
    .dark-table tr:hover td { background: rgba(255, 255, 255, 0.03); }
    .table-wrap {
        background: var(--card-bg); border-radius: 16px;
        border: 1px solid rgba(255, 255, 255, 0.05);
        overflow: hidden; overflow-x: auto;
    }
</style>
""", unsafe_allow_html=True)

# ── Constants ─────────────────────────────────────────────────────────────────

DEFAULT_API  = "http://localhost:8000"
AGENT_NAMES  = ["sec_analyst", "scorer", "evidence_agent", "value_creator"]
AGENT_LABELS = {
    "sec_analyst":    "SEC Analyst",
    "scorer":         "Scorer",
    "evidence_agent": "Evidence",
    "value_creator":  "Value Creator",
}
C = {
    "purple":  "#c084fc",
    "pink":    "#ec4899",
    "cyan":    "#06b6d4",
    "emerald": "#10b981",
    "yellow":  "#eab308",
    "red":     "#ef4444",
    "blue":    "#3b82f6",
    "orange":  "#f97316",
}
_CHART = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(color="#cbd5e1", family="Inter, system-ui, sans-serif", size=12),
    margin=dict(l=10, r=10, t=40, b=10),
    legend=dict(bgcolor="rgba(0,0,0,0)", font=dict(color="#cbd5e1")),
    title_font=dict(color="#f1f5f9", size=14),
)
_AXIS = dict(
    gridcolor="rgba(255,255,255,0.05)",
    zerolinecolor="rgba(255,255,255,0.1)",
    tickfont=dict(color="#94a3b8"),
    linecolor="rgba(255,255,255,0.1)",
)

# ── Prometheus helpers ────────────────────────────────────────────────────────

@st.cache_data(ttl=10, show_spinner=False)
def _fetch(api_base: str) -> Tuple[Dict, bool, str]:
    """GET /metrics → parse Prometheus text → structured dict."""
    try:
        r = requests.get(f"{api_base}/metrics", timeout=5)
        r.raise_for_status()
        return _parse(r.text), True, ""
    except Exception as exc:
        return {}, False, str(exc)


def _parse(text: str) -> Dict[str, Any]:
    from prometheus_client.parser import text_string_to_metric_families
    out: Dict[str, Any] = {}
    for fam in text_string_to_metric_families(text):
        out[fam.name] = {
            "type": fam.type,
            "samples": [
                {"name": s.name, "labels": dict(s.labels), "value": s.value}
                for s in fam.samples
            ],
        }
    return out


def _is_counter_sample(sample_name: str, family_name: str) -> bool:
    return sample_name == family_name or sample_name == family_name + "_total"


def _counter(m: Dict, fname: str, lfilter: Dict = None) -> float:
    fam = m.get(fname)
    if not fam:
        return 0.0
    total = 0.0
    for s in fam["samples"]:
        if not _is_counter_sample(s["name"], fname):
            continue
        if lfilter and not all(s["labels"].get(k) == v for k, v in lfilter.items()):
            continue
        total += s["value"]
    return total


def _by_label(m: Dict, fname: str, lkey: str) -> Dict[str, float]:
    fam = m.get(fname)
    if not fam:
        return {}
    result: Dict[str, float] = {}
    for s in fam["samples"]:
        if not _is_counter_sample(s["name"], fname):
            continue
        k = s["labels"].get(lkey, "unknown")
        result[k] = result.get(k, 0.0) + s["value"]
    return result


def _by_two_labels(m: Dict, fname: str, l1: str, l2: str) -> pd.DataFrame:
    fam = m.get(fname)
    if not fam:
        return pd.DataFrame()
    rows = []
    for s in fam["samples"]:
        if not _is_counter_sample(s["name"], fname):
            continue
        rows.append({l1: s["labels"].get(l1, "?"), l2: s["labels"].get(l2, "?"), "value": s["value"]})
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def _hist_stats(m: Dict, fname: str, label_key: str = "agent_name") -> pd.DataFrame:
    """Compute mean from histogram _sum / _count samples."""
    fam = m.get(fname)
    if not fam:
        return pd.DataFrame()
    sums: Dict[str, float] = {}
    counts: Dict[str, float] = {}
    for s in fam["samples"]:
        k = s["labels"].get(label_key, s["labels"].get("tool_name", "unknown"))
        if s["name"].endswith("_sum"):
            sums[k] = sums.get(k, 0.0) + s["value"]
        elif s["name"].endswith("_count"):
            counts[k] = counts.get(k, 0.0) + s["value"]
    rows = []
    for k in sums:
        cnt  = counts.get(k, 0.0)
        mean = round(sums[k] / cnt, 2) if cnt > 0 else 0.0
        rows.append({"name": k, "mean_s": mean, "calls": int(cnt), "total_s": round(sums[k], 2)})
    return pd.DataFrame(rows) if rows else pd.DataFrame()


def _gauge(m: Dict, fname: str, lkey: str) -> Dict[str, float]:
    fam = m.get(fname)
    if not fam:
        return {}
    return {
        s["labels"].get(lkey, "?"): s["value"]
        for s in fam["samples"]
        if s["name"] == fname
    }


# ── Plotly helpers ────────────────────────────────────────────────────────────

def _pie(labels: List, values: List, title: str = "") -> go.Figure:
    palette = [C["purple"], C["cyan"], C["emerald"], C["pink"], C["yellow"], C["orange"]]
    fig = go.Figure(go.Pie(
        labels=labels, values=values, hole=0.45,
        marker=dict(colors=palette[:len(labels)], line=dict(color="#0f172a", width=2)),
        textfont=dict(color="#f1f5f9"),
    ))
    fig.update_layout(**_CHART, title=title)
    return fig


def _empty_card(msg: str = "No data yet — run a due diligence workflow to populate.") -> None:
    st.markdown(
        f'<div class="modern-card" style="text-align:center;padding:2.5rem 1rem;">'
        f'<p style="color:#475569;font-size:0.9rem;">{msg}</p></div>',
        unsafe_allow_html=True,
    )


def _dark_table(df: pd.DataFrame) -> None:
    """Render a DataFrame as a dark-themed HTML table (no white Streamlit widget)."""
    headers = "".join(f"<th>{c}</th>" for c in df.columns)
    rows = "".join(
        "<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>"
        for _, row in df.iterrows()
    )
    st.markdown(
        f'<div class="table-wrap"><table class="dark-table">'
        f"<thead><tr>{headers}</tr></thead>"
        f"<tbody>{rows}</tbody>"
        f"</table></div>",
        unsafe_allow_html=True,
    )


# ── Sidebar ───────────────────────────────────────────────────────────────────

with st.sidebar:
    st.markdown("""
        <div class="sidebar-title">
            <h2>📡 Observability</h2>
            <p>Live Agent Metrics</p>
        </div>
    """, unsafe_allow_html=True)

    api_base = st.text_input("API Base URL", value=DEFAULT_API, key="obs_api")

    col_r, col_a = st.columns(2)
    with col_r:
        do_refresh = st.button("🔄 Refresh", use_container_width=True)
    with col_a:
        auto_refresh = st.checkbox("Auto 10s", value=False)

    if do_refresh:
        st.cache_data.clear()

    st.divider()
    st.caption(f"Updated: {datetime.now().strftime('%H:%M:%S')}")

    st.markdown("""
        <div style="margin-top:1rem;padding:1rem;background:rgba(192,132,252,0.1);
             border-radius:12px;border:1px solid rgba(192,132,252,0.2);">
            <p style="color:#c084fc;font-size:0.78rem;font-weight:700;
               margin:0 0 0.5rem 0;text-transform:uppercase;letter-spacing:1px;">
               Metrics Source
            </p>
            <code style="font-size:0.75rem;">GET /metrics</code>
            <p style="color:#94a3b8;font-size:0.75rem;margin:0.5rem 0 0 0;line-height:1.5;">
                Prometheus text format<br>
                Parsed via <code>prometheus_client</code>
            </p>
        </div>
    """, unsafe_allow_html=True)

    st.markdown("""
        <div style="margin-top:0.75rem;padding:1rem;background:rgba(6,182,212,0.08);
             border-radius:12px;border:1px solid rgba(6,182,212,0.15);">
            <p style="color:#06b6d4;font-size:0.78rem;font-weight:700;
               margin:0 0 0.5rem 0;text-transform:uppercase;letter-spacing:1px;">
               Tracked Metrics
            </p>
            <ul style="color:#94a3b8;font-size:0.75rem;margin:0;padding-left:1rem;line-height:1.8;">
                <li>Workflow counters</li>
                <li>Agent invocations</li>
                <li>Agent latency (histogram)</li>
                <li>Active agents (gauge)</li>
                <li>Token usage</li>
                <li>MCP tool calls</li>
                <li>HITL approvals</li>
                <li>CS1–CS4 calls</li>
            </ul>
        </div>
    """, unsafe_allow_html=True)

# Auto-refresh
if auto_refresh:
    time.sleep(10)
    st.rerun()

# ── Fetch ─────────────────────────────────────────────────────────────────────

metrics, online, err = _fetch(api_base)

# ── Hero ──────────────────────────────────────────────────────────────────────

badge = (
    '<span class="status-badge"><span class="status-dot"></span>API Online</span>'
    if online else
    '<span class="status-badge offline"><span class="status-dot"></span>API Offline</span>'
)

st.markdown(f"""
    <div class="hero-section">
        <div class="hero-content">
            <h1 class="hero-title">📡 Agent Observability</h1>
            <p class="hero-subtitle">
                Live Prometheus metrics from the agentic due-diligence workflow —
                workflow throughput, agent latency, token consumption, HITL events, and service call breakdown.
            </p>
            <div style="margin-top:1.25rem;">{badge}</div>
        </div>
    </div>
""", unsafe_allow_html=True)

if not online:
    st.error(f"Cannot reach `{api_base}/metrics` — {err}")
    st.stop()

# ═══════════════════════════════════════════════════════════════════════════════
# Section 1 — Workflow Overview
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown('<div class="section-title">🔄 Workflow Overview</div>', unsafe_allow_html=True)

started   = _counter(metrics, "dd_workflows_started_total")
completed = _counter(metrics, "dd_workflows_completed_total")
failed    = _counter(metrics, "dd_workflows_failed_total")
rate      = (completed / started * 100) if started > 0 else 0.0

c1, c2, c3, c4 = st.columns(4)
with c1:
    st.markdown(f"""
        <div class="metric-card purple">
            <div class="metric-label">Total Started</div>
            <div class="metric-value">{int(started)}</div>
            <div class="metric-sub">Due diligence runs</div>
        </div>""", unsafe_allow_html=True)
with c2:
    st.markdown(f"""
        <div class="metric-card cyan">
            <div class="metric-label">Completed</div>
            <div class="metric-value">{int(completed)}</div>
            <div class="metric-sub">Successful workflows</div>
        </div>""", unsafe_allow_html=True)
with c3:
    color3 = "red" if failed > 0 else "emerald"
    st.markdown(f"""
        <div class="metric-card {color3}">
            <div class="metric-label">Failed</div>
            <div class="metric-value">{int(failed)}</div>
            <div class="metric-sub">Errored workflows</div>
        </div>""", unsafe_allow_html=True)
with c4:
    color4 = "emerald" if rate >= 80 else "yellow" if rate >= 50 else "red"
    st.markdown(f"""
        <div class="metric-card {color4}">
            <div class="metric-label">Success Rate</div>
            <div class="metric-value">{rate:.1f}%</div>
            <div class="metric-sub">Completed / started</div>
        </div>""", unsafe_allow_html=True)

st.write("")

# Breakdown by assessment type
by_type = _by_label(metrics, "dd_workflows_started_total", "assessment_type")
if by_type:
    df_type = pd.DataFrame([
        {"Assessment Type": k.title(), "Count": int(v), "Category": "Started"}
        for k, v in by_type.items()
    ])
    by_comp  = _by_label(metrics, "dd_workflows_completed_total", "assessment_type")
    by_fail  = _by_label(metrics, "dd_workflows_failed_total",    "assessment_type")
    all_types = sorted(set(list(by_type) + list(by_comp) + list(by_fail)))

    rows = []
    for t in all_types:
        rows += [
            {"Type": t.title(), "Status": "Started",   "Count": int(by_type.get(t, 0))},
            {"Type": t.title(), "Status": "Completed",  "Count": int(by_comp.get(t, 0))},
            {"Type": t.title(), "Status": "Failed",     "Count": int(by_fail.get(t, 0))},
        ]
    df_wf = pd.DataFrame(rows)
    fig_wf = px.bar(
        df_wf, x="Type", y="Count", color="Status", barmode="group",
        color_discrete_map={"Started": C["purple"], "Completed": C["emerald"], "Failed": C["red"]},
        title="Workflows by Assessment Type",
    )
    fig_wf.update_layout(**_CHART)
    fig_wf.update_xaxes(**_AXIS)
    fig_wf.update_yaxes(**_AXIS)
    st.plotly_chart(fig_wf, use_container_width=True)

# ═══════════════════════════════════════════════════════════════════════════════
# Section 2 — Agent Performance
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown('<div class="section-title">🤖 Agent Performance</div>', unsafe_allow_html=True)

col_inv, col_dur = st.columns(2)

with col_inv:
    df_inv = _by_two_labels(metrics, "dd_agent_invocations_total", "agent_name", "status")
    if not df_inv.empty:
        pivot = df_inv.pivot_table(
            index="agent_name", columns="status", values="value", fill_value=0
        ).reset_index()
        pivot.columns.name = None

        fig_inv = go.Figure()
        if "success" in pivot.columns:
            fig_inv.add_trace(go.Bar(
                name="Success", x=pivot["agent_name"], y=pivot["success"],
                marker_color=C["emerald"],
                text=[int(v) for v in pivot["success"]], textposition="auto",
            ))
        if "error" in pivot.columns:
            fig_inv.add_trace(go.Bar(
                name="Error", x=pivot["agent_name"], y=pivot["error"],
                marker_color=C["red"],
                text=[int(v) for v in pivot["error"]], textposition="auto",
            ))
        fig_inv.update_layout(**_CHART, barmode="stack", title="Agent Invocations (success vs error)")
        fig_inv.update_xaxes(**_AXIS)
        fig_inv.update_yaxes(**_AXIS)
        st.plotly_chart(fig_inv, use_container_width=True)
    else:
        _empty_card("No invocation data yet.")

with col_dur:
    df_dur = _hist_stats(metrics, "dd_agent_duration_seconds", "agent_name")
    if not df_dur.empty:
        df_sorted = df_dur.sort_values("mean_s")
        fig_dur = px.bar(
            df_sorted, x="mean_s", y="name", orientation="h",
            title="Mean Agent Duration (seconds)",
            color="mean_s",
            color_continuous_scale=["#8b5cf6", "#c084fc", "#ec4899", "#ef4444"],
            text=df_sorted["mean_s"].apply(lambda x: f"{x:.1f}s"),
        )
        fig_dur.update_layout(**_CHART, coloraxis_showscale=False)
        fig_dur.update_xaxes(**_AXIS, title="seconds")
        fig_dur.update_yaxes(**_AXIS, title="")
        fig_dur.update_traces(textposition="outside")
        st.plotly_chart(fig_dur, use_container_width=True)
    else:
        _empty_card("No duration data yet.")

# Duration stats table
if not df_dur.empty:
    display = df_dur.copy()
    display.columns = ["Agent", "Mean (s)", "Calls", "Total (s)"]
    _dark_table(display)

# ═══════════════════════════════════════════════════════════════════════════════
# Section 3 — Active Agents (Gauge)
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown('<div class="section-title">⚡ Active Agents</div>', unsafe_allow_html=True)

active  = _gauge(metrics, "dd_active_agents", "agent_name")
a_cols  = st.columns(len(AGENT_NAMES))
a_colors = ["purple", "cyan", "emerald", "pink"]

for i, name in enumerate(AGENT_NAMES):
    val   = int(active.get(name, 0))
    color = "emerald" if val > 0 else a_colors[i % len(a_colors)]
    label = AGENT_LABELS.get(name, name)
    with a_cols[i]:
        st.markdown(f"""
            <div class="metric-card {color}" style="text-align:center;min-height:140px;">
                <div class="metric-label">{label}</div>
                <div class="metric-value" style="font-size:3rem;">{val}</div>
                <div class="metric-sub">{'🟢 Running' if val > 0 else '⚪ Idle'}</div>
            </div>""", unsafe_allow_html=True)

st.write("")

# ═══════════════════════════════════════════════════════════════════════════════
# Section 4 — Token Usage
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown('<div class="section-title">🪙 Token Consumption</div>', unsafe_allow_html=True)

tokens = _by_label(metrics, "dd_tokens_used_total", "agent_name")
total_tok = sum(tokens.values())

col_tok_chart, col_tok_meta = st.columns([3, 1])

with col_tok_chart:
    if tokens:
        df_tok = pd.DataFrame([
            {"Agent": k, "Tokens": int(v)} for k, v in tokens.items()
        ]).sort_values("Tokens")
        fig_tok = px.bar(
            df_tok, x="Tokens", y="Agent", orientation="h",
            title="Token Usage by Agent",
            color="Tokens",
            color_continuous_scale=["#8b5cf6", "#c084fc", "#ec4899"],
            text="Tokens",
        )
        fig_tok.update_layout(**_CHART, coloraxis_showscale=False)
        fig_tok.update_xaxes(**_AXIS)
        fig_tok.update_yaxes(**_AXIS, title="")
        fig_tok.update_traces(textposition="outside")
        st.plotly_chart(fig_tok, use_container_width=True)
    else:
        _empty_card("No token data yet.")

with col_tok_meta:
    st.markdown(f"""
        <div class="metric-card purple" style="margin-bottom:1rem;">
            <div class="metric-label">Total Tokens</div>
            <div class="metric-value">{int(total_tok):,}</div>
            <div class="metric-sub">Across all agents</div>
        </div>""", unsafe_allow_html=True)
    if tokens:
        st.write("")
        fig_tok_pie = _pie(
            list(tokens.keys()),
            [int(v) for v in tokens.values()],
            title="Token Split",
        )
        st.plotly_chart(fig_tok_pie, use_container_width=True)

# ═══════════════════════════════════════════════════════════════════════════════
# Section 5 — MCP Tool Calls
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown('<div class="section-title">🔧 MCP Tool Calls</div>', unsafe_allow_html=True)

col_mcp_bar, col_mcp_lat = st.columns(2)

with col_mcp_bar:
    df_mcp = _by_two_labels(metrics, "dd_mcp_tool_calls_total", "tool_name", "status")
    if not df_mcp.empty:
        pivot_mcp = df_mcp.pivot_table(
            index="tool_name", columns="status", values="value", fill_value=0
        ).reset_index()
        pivot_mcp.columns.name = None

        fig_mcp = go.Figure()
        if "success" in pivot_mcp.columns:
            fig_mcp.add_trace(go.Bar(
                name="Success", x=pivot_mcp["tool_name"], y=pivot_mcp["success"],
                marker_color=C["cyan"],
                text=[int(v) for v in pivot_mcp["success"]], textposition="auto",
            ))
        if "error" in pivot_mcp.columns:
            fig_mcp.add_trace(go.Bar(
                name="Error", x=pivot_mcp["tool_name"], y=pivot_mcp["error"],
                marker_color=C["red"],
                text=[int(v) for v in pivot_mcp["error"]], textposition="auto",
            ))
        fig_mcp.update_layout(**_CHART, barmode="group", title="MCP Tool Invocations")
        fig_mcp.update_xaxes(**_AXIS)
        fig_mcp.update_yaxes(**_AXIS)
        st.plotly_chart(fig_mcp, use_container_width=True)
    else:
        _empty_card("No MCP tool call data yet.")

with col_mcp_lat:
    df_mcp_dur = _hist_stats(metrics, "dd_mcp_tool_duration_seconds", "tool_name")
    if not df_mcp_dur.empty:
        df_md_sorted = df_mcp_dur.sort_values("mean_s")
        fig_md = px.bar(
            df_md_sorted, x="mean_s", y="name", orientation="h",
            title="MCP Tool Mean Latency (s)",
            color="mean_s",
            color_continuous_scale=["#06b6d4", "#8b5cf6", "#ec4899"],
            text=df_md_sorted["mean_s"].apply(lambda x: f"{x:.2f}s"),
        )
        fig_md.update_layout(**_CHART, coloraxis_showscale=False)
        fig_md.update_xaxes(**_AXIS, title="seconds")
        fig_md.update_yaxes(**_AXIS, title="")
        fig_md.update_traces(textposition="outside")
        st.plotly_chart(fig_md, use_container_width=True)
    else:
        _empty_card("No MCP latency data yet.")

# ═══════════════════════════════════════════════════════════════════════════════
# Section 6 — HITL Approvals
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown('<div class="section-title">🛡️ HITL Approvals</div>', unsafe_allow_html=True)

hitl_total    = _counter(metrics, "dd_hitl_approvals_total")
hitl_approved = _counter(metrics, "dd_hitl_approvals_total", {"decision": "approved"})
hitl_rejected = _counter(metrics, "dd_hitl_approvals_total", {"decision": "rejected"})
hitl_pending  = _counter(metrics, "dd_hitl_approvals_total", {"decision": "pending"})

h1, h2, h3, h4 = st.columns(4)
with h1:
    st.markdown(f"""
        <div class="metric-card purple">
            <div class="metric-label">HITL Events</div>
            <div class="metric-value">{int(hitl_total)}</div>
            <div class="metric-sub">Gates triggered</div>
        </div>""", unsafe_allow_html=True)
with h2:
    st.markdown(f"""
        <div class="metric-card emerald">
            <div class="metric-label">Approved</div>
            <div class="metric-value">{int(hitl_approved)}</div>
            <div class="metric-sub">Passed through</div>
        </div>""", unsafe_allow_html=True)
with h3:
    color_rej = "red" if hitl_rejected > 0 else "cyan"
    st.markdown(f"""
        <div class="metric-card {color_rej}">
            <div class="metric-label">Rejected</div>
            <div class="metric-value">{int(hitl_rejected)}</div>
            <div class="metric-sub">Blocked by gate</div>
        </div>""", unsafe_allow_html=True)
with h4:
    color_pnd = "yellow" if hitl_pending > 0 else "pink"
    st.markdown(f"""
        <div class="metric-card {color_pnd}">
            <div class="metric-label">Pending</div>
            <div class="metric-value">{int(hitl_pending)}</div>
            <div class="metric-sub">Awaiting decision</div>
        </div>""", unsafe_allow_html=True)

st.write("")

df_hitl = _by_two_labels(metrics, "dd_hitl_approvals_total", "reason", "decision")
if not df_hitl.empty:
    col_pie1, col_pie2 = st.columns(2)
    with col_pie1:
        by_reason = df_hitl.groupby("reason")["value"].sum().reset_index()
        by_reason = by_reason[by_reason["value"] > 0]
        if not by_reason.empty:
            fig_r = _pie(by_reason["reason"].tolist(), by_reason["value"].tolist(), "HITL Triggers by Reason")
            st.plotly_chart(fig_r, use_container_width=True)
    with col_pie2:
        by_dec = df_hitl.groupby("decision")["value"].sum().reset_index()
        by_dec = by_dec[by_dec["value"] > 0]
        if not by_dec.empty:
            fig_d = _pie(by_dec["decision"].tolist(), by_dec["value"].tolist(), "HITL Outcomes by Decision")
            st.plotly_chart(fig_d, use_container_width=True)
else:
    _empty_card("No HITL data yet.")

# ═══════════════════════════════════════════════════════════════════════════════
# Section 7 — CS1–CS4 Client Calls
# ═══════════════════════════════════════════════════════════════════════════════

st.markdown('<div class="section-title">🔌 CS Backend Client Calls</div>', unsafe_allow_html=True)

df_cs = _by_two_labels(metrics, "dd_cs_client_calls_total", "service", "status")

if not df_cs.empty:
    col_cs_chart, col_cs_table = st.columns([3, 2])

    with col_cs_chart:
        pivot_cs = df_cs.pivot_table(
            index="service", columns="status", values="value", fill_value=0
        ).reset_index()
        pivot_cs.columns.name = None

        fig_cs = go.Figure()
        if "success" in pivot_cs.columns:
            fig_cs.add_trace(go.Bar(
                name="Success",
                x=pivot_cs["service"].str.upper(),
                y=pivot_cs["success"],
                marker_color=C["emerald"],
                text=[int(v) for v in pivot_cs["success"]], textposition="auto",
            ))
        if "error" in pivot_cs.columns:
            fig_cs.add_trace(go.Bar(
                name="Error",
                x=pivot_cs["service"].str.upper(),
                y=pivot_cs["error"],
                marker_color=C["red"],
                text=[int(v) for v in pivot_cs["error"]], textposition="auto",
            ))
        fig_cs.update_layout(**_CHART, barmode="group", title="CS1–CS4 Service Call Breakdown")
        fig_cs.update_xaxes(**_AXIS)
        fig_cs.update_yaxes(**_AXIS)
        st.plotly_chart(fig_cs, use_container_width=True)

    with col_cs_table:
        display_cs = df_cs.copy()
        display_cs.columns = ["Service", "Status", "Count"]
        display_cs["Service"] = display_cs["Service"].str.upper()
        display_cs["Count"]   = display_cs["Count"].astype(int)
        display_cs = display_cs.sort_values(["Service", "Status"])
        _dark_table(display_cs)
else:
    _empty_card("No CS client call data yet.")

# Also show endpoint-level breakdown if available
df_cs_ep = _by_two_labels(metrics, "dd_cs_client_calls_total", "endpoint", "status")
if not df_cs_ep.empty:
    with st.expander("📋 Endpoint-level breakdown"):
        pivot_ep = df_cs_ep.pivot_table(
            index="endpoint", columns="status", values="value", fill_value=0
        ).reset_index()
        pivot_ep.columns.name = None
        pivot_ep["Total"] = pivot_ep.drop(columns=["endpoint"]).sum(axis=1)
        pivot_ep = pivot_ep.sort_values("Total", ascending=False).drop(columns=["Total"])
        _dark_table(pivot_ep)

# ═══════════════════════════════════════════════════════════════════════════════
# Section 8 — Agent Errors (only shown if errors exist)
# ═══════════════════════════════════════════════════════════════════════════════

errors = _by_label(metrics, "dd_agent_errors_total", "agent_name")
errors = {k: v for k, v in errors.items() if v > 0}

if errors:
    st.markdown('<div class="section-title">🚨 Agent Errors</div>', unsafe_allow_html=True)
    df_err = pd.DataFrame([{"Agent": k, "Errors": int(v)} for k, v in errors.items()])
    fig_err = px.bar(
        df_err, x="Agent", y="Errors",
        title="Errors by Agent",
        color_discrete_sequence=[C["red"]],
        text="Errors",
    )
    fig_err.update_layout(**_CHART)
    fig_err.update_xaxes(**_AXIS)
    fig_err.update_yaxes(**_AXIS)
    fig_err.update_traces(textposition="outside")
    st.plotly_chart(fig_err, use_container_width=True)

# ── Footer ────────────────────────────────────────────────────────────────────

st.divider()
st.markdown(f"""
    <div style="text-align:center;padding:1rem 0;">
        <p style="color:#475569;font-size:0.8rem;margin:0;">
            📡 Source: <code>{api_base}/metrics</code> &nbsp;·&nbsp;
            Prometheus text format &nbsp;·&nbsp;
            Cache TTL: 10s &nbsp;·&nbsp;
            {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
        </p>
    </div>
""", unsafe_allow_html=True)
