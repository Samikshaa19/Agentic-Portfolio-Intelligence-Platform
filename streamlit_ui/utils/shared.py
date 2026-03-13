"""
utils/shared.py — single source of truth for the CS4 UI layer.

All pages import DIMENSIONS, get_level(), level_badge(), etc. from here.
Mirrors app/models/enums.py — no redefinition across pages.
"""

from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Tuple

# ── Dimensions (mirrors Dimension enum in app/models/enums.py) ────────────────
DIMENSIONS: List[Dict[str, str]] = [
    {"key": "data_infrastructure", "label": "Data Infrastructure"},
    {"key": "ai_governance",       "label": "AI Governance"},
    {"key": "technology_stack",    "label": "Technology Stack"},
    {"key": "talent",              "label": "Talent"},
    {"key": "leadership",          "label": "Leadership"},
    {"key": "use_case_portfolio",  "label": "Use Case Portfolio"},
    {"key": "culture",             "label": "Culture"},
]

DIM_KEY_TO_LABEL: Dict[str, str] = {d["key"]: d["label"] for d in DIMENSIONS}
DIM_KEYS         = [d["key"]   for d in DIMENSIONS]
DIM_LABELS       = [d["label"] for d in DIMENSIONS]

# ── Score levels (mirrors ScoreLevel enum) ────────────────────────────────────
@dataclass
class ScoreLevelMeta:
    label: str
    min_score: int
    max_score: int
    color: str  # hex

SCORE_LEVELS: List[ScoreLevelMeta] = [
    ScoreLevelMeta("Nascent",    0,  19, "#ef4444"),
    ScoreLevelMeta("Developing", 20, 39, "#f97316"),
    ScoreLevelMeta("Capable",    40, 59, "#eab308"),
    ScoreLevelMeta("Advanced",   60, 79, "#3b82f6"),
    ScoreLevelMeta("Excellent",  80, 100,"#22c55e"),
]

def get_level(score: float) -> ScoreLevelMeta:
    for lvl in SCORE_LEVELS:
        if lvl.min_score <= score <= lvl.max_score:
            return lvl
    return SCORE_LEVELS[0]

def level_badge(score: float) -> str:
    """Inline HTML badge — use with st.markdown(..., unsafe_allow_html=True)."""
    lvl = get_level(score)
    return (
        f'<span style="background:{lvl.color}22;color:{lvl.color};'
        f'border:1px solid {lvl.color}55;border-radius:4px;'
        f'padding:2px 9px;font-size:12px;font-weight:600;">'
        f'{lvl.label}</span>'
    )

def confidence_chip(confidence: float) -> str:
    pct   = round(confidence * 100)
    color = "#22c55e" if pct >= 85 else "#eab308" if pct >= 70 else "#ef4444"
    return f'<span style="color:{color};font-weight:600;">{pct}%</span>'

def mock_banner() -> None:
    """Show once per page when real API is unreachable."""
    import streamlit as st
    st.warning(
        "⚠ API unreachable — showing mock data. "
        "Start your FastAPI server and refresh.",
        icon="⚠",
    )

# ── Mock fallback data ────────────────────────────────────────────────────────
MOCK_ASSESSMENT = {
    "company_id": "NVDA",
    "ticker": "NVDA",
    "org_air_score": 78.4,
    "vr_score": 81.2,
    "hr_score": 74.6,
    "synergy_score": 72.1,
    "confidence": 0.95,
    "ci_lower": 74.1,
    "ci_upper": 82.7,
    "evidence_count": 419,
    "market_cap_percentile": 0.99,
    "position_factor": 0.57,
    # flat floats — matches real API shape
    "dimension_scores": {
        "data_infrastructure": 82.0,
        "ai_governance":       71.0,
        "technology_stack":    89.0,
        "talent":              76.0,
        "leadership":          68.0,
        "use_case_portfolio":  91.0,
        "culture":             55.0,
    },
    "evidence_breakdown": {
        "technology_hiring":   110,
        "digital_presence":    7,
        "innovation_activity": 204,
        "use_case_portfolio":  15,
        "ai_governance":       23,
        "culture":             53,
        "leadership_signals":  7,
    },
}

MOCK_JUSTIFICATION = {
    "dimension": "data_infrastructure",
    "score": 82,
    "level": "Advanced",
    "summary": (
        "NVDA demonstrates strong data infrastructure with a distributed lakehouse "
        "architecture and real-time ML pipelines. GPU-accelerated processing provides "
        "significant competitive advantage. Primary gap to Excellent is the absence of "
        "federated learning across edge deployments."
    ),
    "cited_evidence": [
        {"source": "SEC Item 1 (Business)", "text": "Company operates a global data center network with petabyte-scale storage and sub-millisecond latency for AI inference workloads.", "confidence": 0.92},
        {"source": "Tech Stack Scrape",     "text": "Deployment of Apache Iceberg and Delta Lake for unified batch/streaming processing across 40+ data centers.", "confidence": 0.87},
        {"source": "LinkedIn Job Postings", "text": "47 open roles for Data Platform Engineers and MLOps specialists, indicating active infrastructure expansion.", "confidence": 0.78},
    ],
    "gap_to_next_level": "Implement federated learning across edge deployments; add formal data lineage governance tooling.",
    "rubric_match": {
        "current_criteria": ["distributed storage", "real-time pipelines", "data quality monitoring"],
        "missing_criteria":  ["federated learning", "data lineage"],
    },
}

MOCK_IC_PREP = {
    "company_id": "NVDA",
    "overall_score": 78.4,
    "recommendation": "Strong Buy",
    "executive_summary": (
        "NVDA demonstrates exceptional AI readiness with a strong Org-AI-R score of 78.4, "
        "driven by best-in-class GPU technology infrastructure and a dominant portfolio of "
        "AI use cases. Key strengths include industry-leading technology stack (89/100) and "
        "robust data infrastructure (82/100). Primary investment risks center on organizational "
        "culture gaps (55/100) and governance maturity (71/100). Overall assessment supports "
        "a **Strong Buy** recommendation based on technical capabilities outweighing cultural risks."
    ),
    "strengths": [
        "Best-in-class GPU technology stack (89)",
        "Dominant use case portfolio (91)",
        "Strong data infrastructure (82)",
    ],
    "risks": [
        "Culture & change management gap (55)",
        "AI governance needs improvement (71)",
        "Leadership vision below peers (68)",
    ],
    "dimensions": [
        {
            "key":        d["key"],
            "label":      d["label"],
            "score":      MOCK_ASSESSMENT["dimension_scores"][d["key"]],
            "level":      get_level(MOCK_ASSESSMENT["dimension_scores"][d["key"]]).min_score // 20,
            "level_name": get_level(MOCK_ASSESSMENT["dimension_scores"][d["key"]]).label,
            "summary":    f"{d['label']} analysis: score reflects current capabilities vs. rubric criteria.",
            "gap":        f"Improve {d['label'].lower()} to reach the next level.",
        }
        for d in DIMENSIONS
    ],
}

MOCK_SEARCH_RESULTS = [
    {"source": "SEC Item 1A",       "dimension": "data_infrastructure", "text": "Data center capacity constraints could affect ML pipeline throughput during peak demand.", "confidence": 0.88},
    {"source": "Tech Stack Scrape", "dimension": "technology_stack",    "text": "CUDA 12.x across all production inference nodes with custom kernel optimisations.", "confidence": 0.91},
    {"source": "Glassdoor Reviews", "dimension": "culture_change",      "text": "85% of engineers rate AI-first culture positively; leadership scores 4.6 / 5.", "confidence": 0.74},
]