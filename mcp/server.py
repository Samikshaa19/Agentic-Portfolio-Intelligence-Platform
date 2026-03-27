# """
# mcp/server.py

# MCP (Model Context Protocol) server for the PE Org-AI-R platform.

# Exposes portfolio data, scoring, evidence, and justification as MCP tools
# so that AI agents (LangGraph specialists) can call them in structured workflows.

# Tasks covered:
#     9.2  MCP Server Core  — 6 tools wrapping PortfolioDataService (12 pts)
#     9.3  Resources & Prompts — rubric resource + 4 prompt templates (8 pts)

# Usage (standalone, for testing):
#     poetry run python -m mcp.server

# Usage (from agents):
#     from mcp.server import mcp          # FastMCP instance
#     from mcp.server import get_client   # async context-manager client

# Dependencies (add to pyproject.toml):
#     mcp = ">=1.0"
#     fastmcp = ">=2.0"
# """

import sys
import logging
import os

# ── MUST be first — redirects all output away from stdout ─────────────────────
# MCP uses stdout for JSON. Any print/log to stdout corrupts the stream.
os.environ["FASTMCP_LOG_LEVEL"] = "ERROR"
logging.basicConfig(stream=sys.stderr, level=logging.WARNING)

import structlog
structlog.configure(
    logger_factory=structlog.PrintLoggerFactory(file=sys.stderr)
)

# ── Now safe to import everything else ───────────────────────────────────────
import json
import textwrap
from typing import Any, AsyncIterator, Dict, List, Optional

from fastmcp import FastMCP
from fastmcp.client import Client as MCPClient

logger = structlog.get_logger()

# ── MCP server instance ────────────────────────────────────────────────────────
mcp = FastMCP("pe-org-air")


# ─────────────────────────────────────────────────────────────────────────────
# Lazy service loader — only connects when a tool is actually called,
# NOT at startup. This prevents Claude Desktop's tools/list from timing out.
# ─────────────────────────────────────────────────────────────────────────────

_portfolio_svc = None

def _svc():
    global _portfolio_svc
    if _portfolio_svc is None:
        from app.services.integration.portfolio_data_service import get_portfolio_data_service
        _portfolio_svc = get_portfolio_data_service()
    return _portfolio_svc


# ─────────────────────────────────────────────────────────────────────────────
# Task 9.2 — MCP Tools (9 tools wrapping PortfolioDataService)
# ─────────────────────────────────────────────────────────────────────────────

@mcp.tool()
async def get_portfolio(fund_id: str = "default") -> Dict[str, Any]:
    """
    Return a summary view of every company in the portfolio.

    Each entry contains: ticker, name, sector, org_air, vr_score, hr_score,
    synergy_score, dimension_scores, confidence_interval, delta_since_entry,
    evidence_count.

    Args:
        fund_id: Portfolio / fund identifier. Defaults to "default".

    Returns:
        {"companies": [...], "total": int}
    """
    views = await _svc().get_portfolio_view(fund_id=fund_id)
    companies = [
        {
            "company_id":          v.company_id,
            "ticker":              v.ticker,
            "name":                v.name,
            "sector":              v.sector,
            "org_air":             round(v.org_air, 2),
            "vr_score":            round(v.vr_score, 2),
            "hr_score":            round(v.hr_score, 2),
            "synergy_score":       round(v.synergy_score, 2),
            "dimension_scores":    {k: round(s, 2) for k, s in v.dimension_scores.items()},
            "confidence_interval": [round(v.confidence_interval[0], 2),
                                    round(v.confidence_interval[1], 2)],
            "entry_org_air":       round(v.entry_org_air, 2),
            "delta_since_entry":   round(v.delta_since_entry, 2),
            "evidence_count":      v.evidence_count,
        }
        for v in views
    ]
    return {"companies": companies, "total": len(companies)}


@mcp.tool()
async def get_company(ticker: str) -> Dict[str, Any]:
    """
    Return the full view for a single portfolio company by ticker symbol.

    Args:
        ticker: Stock ticker, e.g. "NVDA", "MSFT", "JPM".

    Returns:
        Full PortfolioCompanyView dict, or {"error": "not_found"} if unknown.
    """
    view = await _svc().get_company_view(ticker)
    if view is None:
        return {"error": "not_found", "ticker": ticker}
    return {
        "company_id":          view.company_id,
        "ticker":              view.ticker,
        "name":                view.name,
        "sector":              view.sector,
        "org_air":             round(view.org_air, 2),
        "vr_score":            round(view.vr_score, 2),
        "hr_score":            round(view.hr_score, 2),
        "synergy_score":       round(view.synergy_score, 2),
        "dimension_scores":    {k: round(s, 2) for k, s in view.dimension_scores.items()},
        "confidence_interval": [round(view.confidence_interval[0], 2),
                                 round(view.confidence_interval[1], 2)],
        "entry_org_air":       round(view.entry_org_air, 2),
        "delta_since_entry":   round(view.delta_since_entry, 2),
        "evidence_count":      view.evidence_count,
    }


@mcp.tool()
async def get_assessment(company_id: str) -> Dict[str, Any]:
    """
    Calculate the Org-AI-R score for a company using CS3 scoring engine.

    Returns the final score, V^R, H^R, synergy score, confidence interval,
    and full dimension breakdown.

    Args:
        company_id: Company ticker, e.g. "NVDA", "MSFT".

    Returns:
        {company_id, org_air, vr_score, hr_score, synergy_score,
         confidence_interval, dimension_scores}
    """
    assessment = await _svc().get_assessment(company_id)
    if assessment is None:
        return {"error": "not_found", "company_id": company_id}
    return {
        "company_id":          company_id,
        "org_air":             round(float(assessment.org_air_score), 2),
        "vr_score":            round(float(assessment.vr_score), 2),
        "hr_score":            round(float(assessment.hr_score), 2),
        "synergy_score":       round(float(assessment.synergy_score), 2),
        "confidence_interval": list(assessment.confidence_interval)
                               if assessment.confidence_interval else [0.0, 0.0],
        "dimension_scores":    {
            d.value: round(float(s.score), 2)
            for d, s in assessment.dimension_scores.items()
        },
        "evidence_count":      getattr(assessment, "evidence_count", 0),
    }


@mcp.tool()
async def get_evidence(
    ticker: str,
    dimension: str = "all",
    limit: int = 10,
) -> Dict[str, Any]:
    """
    Fetch evidence items (signals) for a company from CS2.

    Args:
        ticker:    Stock ticker, e.g. "NVDA".
        dimension: Dimension filter or "all".
        limit:     Max items to return (default 10).

    Returns:
        {"ticker": str, "dimension": str, "count": int, "items": [...]}
    """
    items = await _svc().get_evidence(ticker, dimension=dimension, limit=limit)
    serialised = [
        {
            "signal_id":       str(e.signal_id) if hasattr(e, "signal_id") else None,
            "source_type":     e.source_type.value if hasattr(e, "source_type") else None,
            "signal_category": e.signal_category.value if hasattr(e, "signal_category") else None,
            "content":         e.content[:500] if hasattr(e, "content") else str(e),
            "collected_at":    str(e.collected_at) if hasattr(e, "collected_at") else None,
        }
        for e in items
    ]
    return {"ticker": ticker, "dimension": dimension, "count": len(serialised), "items": serialised}


@mcp.tool()
async def get_justification(ticker: str, dimension: str) -> Dict[str, Any]:
    """
    Generate a CS4 RAG-powered score justification for one dimension.

    Args:
        ticker:    Stock ticker, e.g. "NVDA".
        dimension: One of: data_infrastructure, ai_governance, technology_stack,
                   talent, leadership, use_case_portfolio, culture.

    Returns:
        Justification dict with summary, cited_evidence, gaps, evidence_strength.
    """
    j = await _svc().get_justification(ticker, dimension)
    if j is None:
        return {"error": "not_found", "ticker": ticker, "dimension": dimension}
    return {
        "company_id":        j.company_id,
        "dimension":         j.dimension,
        "score":             round(j.score, 2),
        "level":             j.level,
        "level_name":        j.level_name,
        "summary":           j.summary,
        "cited_evidence":    j.cited_evidence,
        "gaps":              j.gaps,
        "evidence_strength": j.evidence_strength,
    }


@mcp.tool()
async def get_dimension_scores(ticker: str) -> Dict[str, Any]:
    """
    Return a flat dictionary of all 7 dimension scores for a company.

    Args:
        ticker: Stock ticker, e.g. "NVDA".

    Returns:
        {"ticker": str, "scores": {dimension: score, ...}}
    """
    scores = await _svc().get_dimension_scores(ticker)
    return {"ticker": ticker, "scores": {k: round(v, 2) for k, v in scores.items()}}


@mcp.tool()
async def project_ebitda_impact(
    company_id: str,
    entry_score: float,
    target_score: float,
    h_r_score: float,
) -> Dict[str, Any]:
    """
    Project EBITDA impact from AI improvements using the v2.0 model.

    Args:
        company_id:   Company ticker, e.g. "NVDA".
        entry_score:  Current Org-AI-R score (0-100).
        target_score: Target Org-AI-R score after improvements.
        h_r_score:    H^R systematic readiness score (0-100).

    Returns:
        {delta_air, scenarios, risk_adjusted, requires_approval}
    """
    delta_air     = max(0.0, target_score - entry_score)
    h_r_factor    = h_r_score / 100.0
    base_pct      = round(delta_air * 0.15 * h_r_factor, 2)
    conservative  = round(base_pct * 0.6, 2)
    optimistic    = round(base_pct * 1.4, 2)
    risk_adjusted = round(base_pct * 0.8, 2)
    return {
        "company_id":  company_id,
        "delta_air":   round(delta_air, 2),
        "scenarios": {
            "conservative": f"{conservative:.2f}%",
            "base":         f"{base_pct:.2f}%",
            "optimistic":   f"{optimistic:.2f}%",
        },
        "risk_adjusted":     f"{risk_adjusted:.2f}%",
        "requires_approval": base_pct > 5.0,
    }


@mcp.tool()
async def run_gap_analysis(
    company_id: str,
    target_org_air: float = 80.0,
) -> Dict[str, Any]:
    """
    Analyze gaps between current scores and target, generate a 100-day plan.

    Args:
        company_id:     Company ticker, e.g. "NVDA".
        target_org_air: Target Org-AI-R score (default 80).

    Returns:
        {company_id, current_org_air, target_org_air, gap_by_dimension,
         priority_ranking, initiatives, investment_estimate_usd}
    """
    assessment = await _svc().get_assessment(company_id)
    if assessment is None:
        return {"error": "not_found", "company_id": company_id}

    current_scores  = {d.value: round(float(s.score), 2) for d, s in assessment.dimension_scores.items()}
    current_org_air = round(float(assessment.org_air_score), 2)
    gap_by_dim      = {dim: round(max(0.0, target_org_air - score), 2) for dim, score in current_scores.items()}
    priority        = sorted(gap_by_dim, key=lambda d: gap_by_dim[d], reverse=True)

    _initiatives = {
        "data_infrastructure": "Build centralised feature store and real-time data pipelines",
        "ai_governance":       "Establish AI ethics board and model risk management framework",
        "technology_stack":    "Accelerate cloud migration and adopt MLOps platform",
        "talent":              "Launch AI talent acquisition programme; set up ML internship pipeline",
        "leadership":          "Appoint Chief AI Officer; add AI expertise to the board",
        "use_case_portfolio":  "Identify and fund 3 production AI pilots with clear ROI targets",
        "culture":             "Roll out AI literacy training; create internal AI innovation fund",
    }

    return {
        "company_id":              company_id,
        "current_org_air":         current_org_air,
        "target_org_air":          target_org_air,
        "gap_by_dimension":        gap_by_dim,
        "priority_ranking":        priority,
        "initiatives": [
            {
                "dimension":       dim,
                "current_score":   current_scores.get(dim, 0),
                "gap":             gap_by_dim.get(dim, 0),
                "initiative":      _initiatives.get(dim, "Review dimension evidence and set targets"),
                "timeline_days":   100,
                "expected_uplift": f"+{min(gap_by_dim.get(dim, 0) * 0.6, 20):.0f} pts",
            }
            for dim in priority[:3]
        ],
        "investment_estimate_usd": len(priority) * 500_000,
    }


@mcp.tool()
async def get_portfolio_summary(fund_id: str = "growth_fund_v") -> Dict[str, Any]:
    """
    Get fund portfolio summary with Fund-AI-R score and company breakdown.

    Args:
        fund_id: Portfolio / fund identifier.

    Returns:
        {fund_id, fund_air, company_count, companies}
    """
    portfolio = await _svc().get_portfolio_view(fund_id=fund_id)
    fund_air  = round(sum(c.org_air for c in portfolio) / len(portfolio), 1) if portfolio else 0.0
    return {
        "fund_id":       fund_id,
        "fund_air":      fund_air,
        "company_count": len(portfolio),
        "companies": [
            {"ticker": c.ticker, "org_air": round(c.org_air, 2), "sector": c.sector}
            for c in portfolio
        ],
    }


# ─────────────────────────────────────────────────────────────────────────────
# Task 9.3 — MCP Resources
# ─────────────────────────────────────────────────────────────────────────────

_rubric: Dict[str, Any] = {
    "scoring_scale": {
        "description": "Org-AI-R uses a 0-100 continuous scale built from 7 weighted dimensions.",
        "levels": {
            5: {"label": "Excellent",  "range": "80-100"},
            4: {"label": "Good",       "range": "60-79"},
            3: {"label": "Adequate",   "range": "40-59"},
            2: {"label": "Developing", "range": "20-39"},
            1: {"label": "Nascent",    "range": "0-19"},
        },
    },
    "dimensions": {
        "data_infrastructure": {"description": "Quality, completeness, and governance of data pipelines and storage."},
        "ai_governance":       {"description": "Policies, accountability structures, and risk controls around AI use."},
        "technology_stack":    {"description": "Modernity and scalability of core technology infrastructure."},
        "talent":              {"description": "Depth, seniority, and retention of AI/ML talent."},
        "leadership":          {"description": "Executive commitment to and experience with AI transformation."},
        "use_case_portfolio":  {"description": "Breadth and revenue impact of production AI use cases."},
        "culture":             {"description": "Organisational readiness and employee attitude toward AI adoption."},
    },
    "composite_formula": {
        "org_air": "Weighted mean of 7 dimension scores x V^R x H^R x synergy adjustments",
        "vr":      "D_w x (1 - 0.25xCV) x (1 - 0.15xmax(0, TC-0.25))",
        "hr":      "Holistic readiness incorporating leadership and culture dimensions",
    },
}


@mcp.resource("resource://rubric")
async def rubric_resource() -> str:
    """Org-AI-R scoring rubric — dimension definitions, scoring levels, composite formula."""
    return json.dumps(_rubric, indent=2)


@mcp.resource("resource://dimensions")
async def dimensions_resource() -> str:
    """List of the 7 Org-AI-R dimensions with their string enum values."""
    return json.dumps({
        "dimensions": [
            "data_infrastructure", "ai_governance", "technology_stack",
            "talent", "leadership", "use_case_portfolio", "culture",
        ],
        "note": "Pass these exact strings to dimension-aware tools.",
    }, indent=2)


# ─────────────────────────────────────────────────────────────────────────────
# Task 9.3 — MCP Prompts
# ─────────────────────────────────────────────────────────────────────────────

@mcp.prompt()
async def due_diligence_prompt(ticker: str, assessment_type: str = "full") -> str:
    """Master prompt for a full or screening due-diligence run on a company."""
    screening_note = (
        "This is a SCREENING assessment — skip the value-creation plan step."
        if assessment_type == "screening"
        else "This is a FULL assessment — include a value-creation plan."
    )
    return textwrap.dedent(f"""
        You are a private-equity AI analyst running a due-diligence assessment for {ticker}.
        {screening_note}

        Follow these steps in order:
        1. Call get_company(ticker="{ticker}") to load baseline scores.
        2. Call get_assessment(ticker="{ticker}") for the detailed CS3 breakdown.
        3. Call get_evidence(ticker="{ticker}", dimension="all") to gather raw signals.
        4. For each of the 7 dimensions, call get_justification(ticker="{ticker}", dimension=<dim>).
        5. Identify the 3 lowest-scoring dimensions as priority improvement areas.
        6. {"Produce a value-creation plan targeting those 3 dimensions." if assessment_type == "full" else "Summarise findings in a screening memo."}
        7. Flag requires_approval=True if org_air > 85.
    """).strip()


@mcp.prompt()
async def sec_analysis_prompt(ticker: str) -> str:
    """Prompt for the SEC specialist agent."""
    return textwrap.dedent(f"""
        You are a SEC filing analyst for {ticker}.
        1. Call get_evidence(ticker="{ticker}", dimension="sec_item_1_business")
        2. Call get_evidence(ticker="{ticker}", dimension="sec_item_1a_risk_factors")
        3. Call get_evidence(ticker="{ticker}", dimension="sec_item_7_mda")
        4. Map each finding to the relevant Org-AI-R dimension.
        5. Return: {{"findings": [...], "risk_flags": [...], "ai_mentions_count": int}}
    """).strip()


@mcp.prompt()
async def scoring_prompt(ticker: str) -> str:
    """Prompt for the scoring specialist agent."""
    return textwrap.dedent(f"""
        You are a scoring analyst for {ticker}.
        1. Load resource "resource://rubric" for scoring criteria.
        2. Call get_dimension_scores(ticker="{ticker}").
        3. Call get_assessment(ticker="{ticker}") for V^R, H^R, CI details.
        4. Note any dimension scoring < 40 as a gap.
        5. Return structured scoring summary with rationale.
    """).strip()


@mcp.prompt()
async def value_creation_prompt(ticker: str, gap_dimensions: List[str]) -> str:
    """Prompt for the value-creation specialist agent."""
    dims_str = ", ".join(gap_dimensions) if gap_dimensions else "the lowest-scoring dimensions"
    return textwrap.dedent(f"""
        You are a value-creation strategist for {ticker}.
        Priority dimensions: {dims_str}

        For each dimension:
        1. Call get_justification(ticker="{ticker}", dimension=<dim>).
        2. Propose 2-3 concrete 100-day initiatives.
        3. Estimate expected score uplift.
        4. Identify quick wins achievable within 30 days.
    """).strip()


# ─────────────────────────────────────────────────────────────────────────────
# Client helper — used by agents/specialists.py
# ─────────────────────────────────────────────────────────────────────────────

def get_client() -> MCPClient:
    """Return an MCPClient connected to this server (in-process transport)."""
    return MCPClient(mcp)


# ─────────────────────────────────────────────────────────────────────────────
# Entrypoint
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    mcp.run(transport="stdio")
    
