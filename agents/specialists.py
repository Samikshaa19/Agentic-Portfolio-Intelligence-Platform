# """
# agents/specialists.py

# Task 10.2 — Specialist Agents  (Member A)

# Four agent classes that do the actual due-diligence work.
# Each one:
#   1. Reads what it needs from DueDiligenceState
#   2. Calls MCP tools via get_client() to fetch real data
#   3. Returns a dict of ONLY the fields it wants to update in the state

# Exported instances (used by agents/supervisor.py):
#     sec_agent       — sec_agent.analyze(state)
#     scoring_agent   — scoring_agent.calculate(state)
#     evidence_agent  — evidence_agent.justify(state)
#     value_agent     — value_agent.plan(state)
# """

# from datetime import datetime, timezone
# from typing import Any, Dict, List

# import structlog

# from agents.state import AgentMessage, DueDiligenceState
# import importlib.util
# from pathlib import Path
# _server_path = Path(__file__).parent.parent / "mcp" / "server.py"
# _spec = importlib.util.spec_from_file_location("pe_mcp_server", _server_path)
# _mcp_server = importlib.util.module_from_spec(_spec)
# _spec.loader.exec_module(_mcp_server)
# get_client = _mcp_server.get_client

# logger = structlog.get_logger()

# _HITL_HIGH = 85.0
# _HITL_LOW  = 40.0

# _ALL_DIMENSIONS = [
#     "data_infrastructure", "ai_governance", "technology_stack",
#     "talent", "leadership", "use_case_portfolio", "culture",
# ]


# def _now() -> datetime:
#     return datetime.now(timezone.utc)


# def _msg(agent_name: str, content: str, role: str = "assistant") -> AgentMessage:
#     return {"role": role, "content": content, "agent_name": agent_name, "timestamp": _now()}

# def _unwrap(result) -> dict:
#     """
#     Unwrap a CallToolResult into a plain dict.
    
#     client.call_tool() returns a CallToolResult object with:
#         .data      -> the plain dict returned by the tool function  ← use this
#         .is_error  -> bool
#         .content   -> list of TextContent objects
#     """
#     if result is None:
#         return {}
#     # Already a dict (e.g. in tests where call_tool is mocked to return a dict)
#     if isinstance(result, dict):
#         return result
#     # CallToolResult object — extract .data
#     data = getattr(result, "data", None)
#     if data is None:
#         # Fallback: try to parse from .content text blocks
#         content = getattr(result, "content", [])
#         if content:
#             import json
#             try:
#                 return json.loads(content[0].text)
#             except Exception:
#                 pass
#         return {}
#     return data if isinstance(data, dict) else {}
# # ── Agent 1 — SEC Analysis ────────────────────────────────────────────────────

# class SecAgent:
#     async def analyze(self, state: DueDiligenceState) -> Dict[str, Any]:
#         ticker = state["company_id"]
#         logger.info("sec_agent_started", ticker=ticker)
#         findings: List[Dict] = []
#         risk_flags: List[str] = []
#         ai_mentions = 0
#         sec_sections = ["sec_item_1_business", "sec_item_1a_risk_factors", "sec_item_7_mda"]
#         section_to_dimensions = {
#             "sec_item_1_business":      ["use_case_portfolio", "technology_stack"],
#             "sec_item_1a_risk_factors": ["ai_governance", "data_infrastructure"],
#             "sec_item_7_mda":           ["leadership", "use_case_portfolio"],
#         }
#         try:
#             async with get_client() as client:
#                 for section in sec_sections:
#                     raw = await client.call_tool(
#                         "get_evidence",
#                         {"ticker": ticker, "dimension": section, "limit": 10},
#                     )
#                     result = _unwrap(raw)   
#                     items = result.get("items", [])
#                     dims  = section_to_dimensions.get(section, [])
#                     for item in items:
#                         content = item.get("content", "")
#                         ai_kws = ["artificial intelligence", "machine learning", "ai ",
#                                   " ml ", "deep learning", "neural", "automation",
#                                   "algorithm", "data science"]
#                         is_ai = any(kw in content.lower() for kw in ai_kws)
#                         if is_ai:
#                             ai_mentions += 1
#                         findings.append({"source": section, "dimensions": dims,
#                                          "content": content[:300], "is_ai_signal": is_ai})
#                         if section == "sec_item_1a_risk_factors" and is_ai:
#                             risk_flags.append(content[:150])

#             dimensions_covered = list({d for f in findings for d in f.get("dimensions", [])})
#             sec_analysis = {
#                 "company_id": ticker, "findings": findings,
#                 "dimensions_covered": dimensions_covered,
#                 "ai_mentions_count": ai_mentions, "risk_flags": risk_flags[:5],
#             }
#             logger.info("sec_agent_complete", ticker=ticker, findings=len(findings))
#             return {
#                 "sec_analysis": sec_analysis,
#                 "messages": [_msg("sec_analyst",
#                     f"SEC analysis complete for {ticker}: {len(findings)} findings, "
#                     f"{ai_mentions} AI mentions, {len(risk_flags)} risk flags.")],
#             }
#         except Exception as e:
#             logger.error("sec_agent_failed", ticker=ticker, error=str(e))
#             return {
#                 "sec_analysis": {"company_id": ticker, "findings": [],
#                                  "dimensions_covered": [], "ai_mentions_count": 0,
#                                  "risk_flags": [], "error": str(e)},
#                 "messages": [_msg("sec_analyst", f"SEC analysis failed for {ticker}: {e}")],
#             }

# sec_agent = SecAgent()


# # ── Agent 2 — Scoring ─────────────────────────────────────────────────────────

# class ScoringAgent:
#     async def calculate(self, state: DueDiligenceState) -> Dict[str, Any]:
#         ticker = state["company_id"]
#         logger.info("scoring_agent_started", ticker=ticker)
#         try:
#             async with get_client() as client:
#                 # calculate_org_air_score is the spec-named tool; falls back to get_assessment
#                 raw_assessment = await client.call_tool(
#                     "get_assessment", {"company_id": ticker})
#                 raw_dim_scores = await client.call_tool(
#                     "get_dimension_scores", {"ticker": ticker})

#             if "error" in assessment:
#                 raise ValueError(f"Assessment not founresult.getd for {ticker}")
#             assessment = _unwrap(raw_assessment)   
#             dim_scores = _unwrap(raw_dim_scores)

#             org_air = assessment.get("org_air", 0.0)
#             scores  = dim_scores.get("scores", {})
#             gaps    = [d for d, s in scores.items() if s < _HITL_LOW]

#             scoring_result = {
#                 "org_air":            org_air,
#                 "vr_score":           assessment.get("vr_score"),
#                 "hr_score":           assessment.get("hr_score"),
#                 "synergy_score":      assessment.get("synergy_score"),
#                 "dimension_scores":   scores,
#                 "confidence_interval": assessment.get("confidence_interval", [0, 0]),
#                 "gaps":               gaps,
#             }

#             requires_approval = org_air > _HITL_HIGH or org_air < _HITL_LOW
#             approval_reason = approval_status = None
#             if org_air > _HITL_HIGH:
#                 approval_reason = (
#                     f"Score {org_air} > {_HITL_HIGH} — high-conviction deal requires partner sign-off.")
#             elif org_air < _HITL_LOW:
#                 approval_reason = (
#                     f"Score {org_air} < {_HITL_LOW} — distressed asset requires partner sign-off.")
#             if requires_approval:
#                 approval_status = "pending"

#             msg = f"Scoring complete for {ticker}: Org-AI-R = {org_air}. Gaps: {gaps or 'none'}."
#             if requires_approval:
#                 msg += f" HITL triggered: {approval_reason}"

#             logger.info("scoring_agent_complete", ticker=ticker, org_air=org_air)
#             updates: Dict[str, Any] = {
#                 "scoring_result": scoring_result,
#                 "messages": [_msg("scorer", msg)],
#             }
#             if requires_approval:
#                 updates["requires_approval"] = True
#                 updates["approval_reason"]   = approval_reason
#                 updates["approval_status"]   = approval_status
#             return updates

#         except Exception as e:
#             logger.error("scoring_agent_failed", ticker=ticker, error=str(e))
#             return {
#                 "scoring_result": {"org_air": 0.0, "error": str(e)},
#                 "messages": [_msg("scorer", f"Scoring failed for {ticker}: {e}")],
#             }

# scoring_agent = ScoringAgent()


# # ── Agent 3 — Evidence / Justification ───────────────────────────────────────

# class EvidenceAgent:
#     async def justify(self, state: DueDiligenceState) -> Dict[str, Any]:
#         ticker = state["company_id"]
#         logger.info("evidence_agent_started", ticker=ticker)
#         justifications: Dict[str, Any] = {}
#         try:
#             async with get_client() as client:
#                 # Fetch raw evidence across all dimensions first (spec: get_company_evidence)
#                 raw_evidence = await client.call_tool(
#                     "get_evidence", {"ticker": ticker, "dimension": "all", "limit": 20})
#                 raw_count = raw_evidence.get("count", 0)

#                 for dimension in _ALL_DIMENSIONS:
#                     try:
#                         # Generate justification per dimension (spec: generate_justification)
#                         result = await client.call_tool(
#                             "get_justification", {"ticker": ticker, "dimension": dimension})

#                         if "error" not in result:
#                             justifications[dimension] = {
#                                 "score":              result.get("score"),
#                                 "level":              result.get("level"),
#                                 "level_name":         result.get("level_name"),
#                                 "summary":            result.get("summary"),
#                                 "cited_evidence":     result.get("cited_evidence", []),
#                                 "gaps":               result.get("gaps", []),
#                                 "evidence_strength":  result.get("evidence_strength"),
#                                 "raw_evidence_count": raw_count,
#                             }
#                         else:
#                             justifications[dimension] = {"error": result["error"]}
#                     except Exception as dim_err:
#                         justifications[dimension] = {"error": str(dim_err)}

#             successful = sum(1 for v in justifications.values() if "error" not in v)
#             logger.info("evidence_agent_complete", ticker=ticker, successful=successful)
#             return {
#                 "evidence_justifications": {
#                     "company_id":       ticker,
#                     "justifications":   justifications,
#                     "total_evidence":   raw_count,
#                 },
#                 "messages": [_msg("evidence_agent",
#                     f"Evidence justifications complete for {ticker}: "
#                     f"{successful}/{len(_ALL_DIMENSIONS)} dimensions justified. "
#                     f"{raw_count} raw evidence items retrieved.")],
#             }
#         except Exception as e:
#             logger.error("evidence_agent_failed", ticker=ticker, error=str(e))
#             return {
#                 "evidence_justifications": {
#                     "company_id": ticker, "justifications": {}, "error": str(e)},
#                 "messages": [_msg("evidence_agent",
#                     f"Evidence agent failed for {ticker}: {e}")],
#             }

# evidence_agent = EvidenceAgent()


# # ── Agent 4 — Value Creation ──────────────────────────────────────────────────

# class ValueAgent:
#     async def plan(self, state: DueDiligenceState) -> Dict[str, Any]:
#         ticker   = state["company_id"]
#         logger.info("value_agent_started", ticker=ticker)
#         scoring  = state.get("scoring_result") or {}
#         gap_dims: List[str] = scoring.get("gaps", [])
#         if not gap_dims:
#             dim_scores = scoring.get("dimension_scores", {})
#             gap_dims = (
#                 sorted(dim_scores, key=lambda d: dim_scores[d])[:3]
#                 if dim_scores else _ALL_DIMENSIONS[:3]
#             )
#         logger.info("value_agent_gap_dims", ticker=ticker, gaps=gap_dims)

#         gap_analysis: Dict[str, Any] = {}
#         initiatives:  List[Dict]     = []
#         quick_wins:   List[str]      = []

#         try:
#             async with get_client() as client:
#                 # Run gap analysis against target score (spec: run_gap_analysis)
#                 gap_result = await client.call_tool(
#                     "run_gap_analysis", {"company_id": ticker, "target_org_air": 80.0})

#                 # Project EBITDA impact (spec: project_ebitda_impact)
#                 entry_score = scoring.get("org_air", 50.0)
#                 h_r_score   = scoring.get("hr_score", 50.0)
#                 ebitda_result = await client.call_tool(
#                     "project_ebitda_impact", {
#                         "company_id":   ticker,
#                         "entry_score":  entry_score,
#                         "target_score": 80.0,
#                         "h_r_score":    h_r_score,
#                     })
#                 requires_ebitda_approval = ebitda_result.get("requires_approval", False)

#                 # Per-dimension justification for gap narrative
#                 for dimension in gap_dims:
#                     result = await client.call_tool(
#                         "get_justification", {"ticker": ticker, "dimension": dimension})
#                     if "error" in result:
#                         continue
#                     score = result.get("score", 0)
#                     gaps  = result.get("gaps", [])
#                     gap_analysis[dimension] = {
#                         "current_score": score,
#                         "gaps":          gaps,
#                         "summary":       result.get("summary", ""),
#                     }
#                     initiatives.append({
#                         "dimension":       dimension,
#                         "initiative":      (
#                             f"Improve {dimension.replace('_', ' ')} — "
#                             f"address: {gaps[0] if gaps else 'identified gaps'}"),
#                         "timeline_days":   90,
#                         "expected_uplift": "+10–15 points",
#                         "owner":           "Portfolio Operations",
#                     })
#                     if gaps:
#                         quick_wins.append(f"{dimension}: {gaps[0]}")

#             value_creation_plan = {
#                 "company_id": ticker,
#                 "gap_analysis": {
#                     "priority_dimensions": gap_dims,
#                     "dimension_detail":    gap_analysis,
#                     "initiatives":         initiatives,
#                     "quick_wins":          quick_wins[:3],
#                     "run_gap_analysis":    gap_result,
#                     "projected_ebitda":    ebitda_result,
#                 },
#             }

#             ebitda_base = ebitda_result.get("scenarios", {}).get("base", "?")
#             msg = (
#                 f"Value-creation plan complete for {ticker}: "
#                 f"{len(initiatives)} initiatives across {len(gap_dims)} priority dimensions. "
#                 f"Projected EBITDA impact: {ebitda_base}."
#             )
#             if requires_ebitda_approval:
#                 msg += f" EBITDA {ebitda_base} > 5% — HITL required."

#             logger.info("value_agent_complete", ticker=ticker, initiatives=len(initiatives))

#             updates: Dict[str, Any] = {
#                 "value_creation_plan": value_creation_plan,
#                 "messages": [_msg("value_creator", msg)],
#             }
#             if requires_ebitda_approval:
#                 updates["requires_approval"] = True
#                 updates["approval_reason"]   = (
#                     state.get("approval_reason") or
#                     f"EBITDA {ebitda_base} > 5% — requires partner approval")
#                 updates["approval_status"] = "pending"
#             return updates

#         except Exception as e:
#             logger.error("value_agent_failed", ticker=ticker, error=str(e))
#             return {
#                 "value_creation_plan": {
#                     "company_id": ticker, "gap_analysis": {}, "error": str(e)},
#                 "messages": [_msg("value_creator",
#                     f"Value agent failed for {ticker}: {e}")],
#             }

# value_agent = ValueAgent()



"""
agents/specialists.py

Task 10.2 — Specialist Agents  (Member A)

FIX: client.call_tool() returns a CallToolResult object, not a plain dict.
     Must use result.data to get the actual dict payload.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List

import structlog

from agents.state import AgentMessage, DueDiligenceState
import importlib.util
from pathlib import Path
_server_path = Path(__file__).parent.parent / "mcp" / "server.py"
_spec = importlib.util.spec_from_file_location("pe_mcp_server", _server_path)
_mcp_server = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mcp_server)
get_client = _mcp_server.get_client

logger = structlog.get_logger()

_HITL_HIGH = 85.0
_HITL_LOW  = 40.0

_ALL_DIMENSIONS = [
    "data_infrastructure", "ai_governance", "technology_stack",
    "talent", "leadership", "use_case_portfolio", "culture",
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _msg(agent_name: str, content: str, role: str = "assistant") -> AgentMessage:
    return {"role": role, "content": content, "agent_name": agent_name, "timestamp": _now()}


def _unwrap(result) -> dict:
    """
    Unwrap a CallToolResult into a plain dict.
    
    client.call_tool() returns a CallToolResult object with:
        .data      -> the plain dict returned by the tool function  ← use this
        .is_error  -> bool
        .content   -> list of TextContent objects
    """
    if result is None:
        return {}
    # Already a dict (e.g. in tests where call_tool is mocked to return a dict)
    if isinstance(result, dict):
        return result
    # CallToolResult object — extract .data
    data = getattr(result, "data", None)
    if data is None:
        # Fallback: try to parse from .content text blocks
        content = getattr(result, "content", [])
        if content:
            import json
            try:
                return json.loads(content[0].text)
            except Exception:
                pass
        return {}
    return data if isinstance(data, dict) else {}


# ── Agent 1 — SEC Analysis ────────────────────────────────────────────────────

class SecAgent:
    async def analyze(self, state: DueDiligenceState) -> Dict[str, Any]:
        ticker = state["company_id"]
        logger.info("sec_agent_started", ticker=ticker)
        findings: List[Dict] = []
        risk_flags: List[str] = []
        ai_mentions = 0
        sec_sections = ["sec_item_1_business", "sec_item_1a_risk_factors", "sec_item_7_mda"]
        section_to_dimensions = {
            "sec_item_1_business":      ["use_case_portfolio", "technology_stack"],
            "sec_item_1a_risk_factors": ["ai_governance", "data_infrastructure"],
            "sec_item_7_mda":           ["leadership", "use_case_portfolio"],
        }
        try:
            async with get_client() as client:
                for section in sec_sections:
                    raw = await client.call_tool(
                        "get_evidence",
                        {"ticker": ticker, "dimension": section, "limit": 10},
                    )
                    result = _unwrap(raw)          # ← FIX: unwrap CallToolResult
                    items = result.get("items", [])
                    dims  = section_to_dimensions.get(section, [])
                    for item in items:
                        content = item.get("content", "")
                        ai_kws = ["artificial intelligence", "machine learning", "ai ",
                                  " ml ", "deep learning", "neural", "automation",
                                  "algorithm", "data science"]
                        is_ai = any(kw in content.lower() for kw in ai_kws)
                        if is_ai:
                            ai_mentions += 1
                        findings.append({"source": section, "dimensions": dims,
                                         "content": content[:300], "is_ai_signal": is_ai})
                        if section == "sec_item_1a_risk_factors" and is_ai:
                            risk_flags.append(content[:150])

            dimensions_covered = list({d for f in findings for d in f.get("dimensions", [])})
            sec_analysis = {
                "company_id": ticker, "findings": findings,
                "dimensions_covered": dimensions_covered,
                "ai_mentions_count": ai_mentions, "risk_flags": risk_flags[:5],
            }
            logger.info("sec_agent_complete", ticker=ticker, findings=len(findings))
            return {
                "sec_analysis": sec_analysis,
                "messages": [_msg("sec_analyst",
                    f"SEC analysis complete for {ticker}: {len(findings)} findings, "
                    f"{ai_mentions} AI mentions, {len(risk_flags)} risk flags.")],
            }
        except Exception as e:
            logger.error("sec_agent_failed", ticker=ticker, error=str(e))
            return {
                "sec_analysis": {"company_id": ticker, "findings": [],
                                 "dimensions_covered": [], "ai_mentions_count": 0,
                                 "risk_flags": [], "error": str(e)},
                "messages": [_msg("sec_analyst", f"SEC analysis failed for {ticker}: {e}")],
            }

sec_agent = SecAgent()


# ── Agent 2 — Scoring ─────────────────────────────────────────────────────────

class ScoringAgent:
    async def calculate(self, state: DueDiligenceState) -> Dict[str, Any]:
        ticker = state["company_id"]
        logger.info("scoring_agent_started", ticker=ticker)
        try:
            async with get_client() as client:
                raw_assessment = await client.call_tool(
                    "get_assessment", {"company_id": ticker})
                raw_dim_scores = await client.call_tool(
                    "get_dimension_scores", {"ticker": ticker})

            assessment = _unwrap(raw_assessment)   # ← FIX
            dim_scores = _unwrap(raw_dim_scores)   # ← FIX

            if "error" in assessment:
                raise ValueError(f"Assessment not found for {ticker}")

            org_air = assessment.get("org_air", 0.0)
            scores  = dim_scores.get("scores", {})
            gaps    = [d for d, s in scores.items() if s < _HITL_LOW]

            scoring_result = {
                "org_air":             org_air,
                "vr_score":            assessment.get("vr_score"),
                "hr_score":            assessment.get("hr_score"),
                "synergy_score":       assessment.get("synergy_score"),
                "dimension_scores":    scores,
                "confidence_interval": assessment.get("confidence_interval", [0, 0]),
                "gaps":                gaps,
            }

            requires_approval = org_air > _HITL_HIGH or org_air < _HITL_LOW
            approval_reason = approval_status = None
            if org_air > _HITL_HIGH:
                approval_reason = (
                    f"Score {org_air} > {_HITL_HIGH} — high-conviction deal requires partner sign-off.")
            elif org_air < _HITL_LOW:
                approval_reason = (
                    f"Score {org_air} < {_HITL_LOW} — distressed asset requires partner sign-off.")
            if requires_approval:
                approval_status = "pending"

            msg = f"Scoring complete for {ticker}: Org-AI-R = {org_air}. Gaps: {gaps or 'none'}."
            if requires_approval:
                msg += f" HITL triggered: {approval_reason}"

            logger.info("scoring_agent_complete", ticker=ticker, org_air=org_air)
            updates: Dict[str, Any] = {
                "scoring_result": scoring_result,
                "messages": [_msg("scorer", msg)],
            }
            if requires_approval:
                updates["requires_approval"] = True
                updates["approval_reason"]   = approval_reason
                updates["approval_status"]   = approval_status
            return updates

        except Exception as e:
            logger.error("scoring_agent_failed", ticker=ticker, error=str(e))
            return {
                "scoring_result": {"org_air": 0.0, "error": str(e)},
                "messages": [_msg("scorer", f"Scoring failed for {ticker}: {e}")],
            }

scoring_agent = ScoringAgent()


# ── Agent 3 — Evidence / Justification ───────────────────────────────────────

class EvidenceAgent:
    async def justify(self, state: DueDiligenceState) -> Dict[str, Any]:
        ticker = state["company_id"]
        logger.info("evidence_agent_started", ticker=ticker)
        justifications: Dict[str, Any] = {}
        raw_count = 0
        try:
            async with get_client() as client:
                raw_evidence_result = await client.call_tool(
                    "get_evidence", {"ticker": ticker, "dimension": "all", "limit": 20})
                raw_evidence = _unwrap(raw_evidence_result)   # ← FIX
                raw_count = raw_evidence.get("count", 0)

                for dimension in _ALL_DIMENSIONS:
                    try:
                        raw_just = await client.call_tool(
                            "get_justification", {"ticker": ticker, "dimension": dimension})
                        result = _unwrap(raw_just)             # ← FIX

                        if "error" not in result:
                            justifications[dimension] = {
                                "score":              result.get("score"),
                                "level":              result.get("level"),
                                "level_name":         result.get("level_name"),
                                "summary":            result.get("summary"),
                                "cited_evidence":     result.get("cited_evidence", []),
                                "gaps":               result.get("gaps", []),
                                "evidence_strength":  result.get("evidence_strength"),
                                "raw_evidence_count": raw_count,
                            }
                        else:
                            justifications[dimension] = {"error": result["error"]}
                    except Exception as dim_err:
                        justifications[dimension] = {"error": str(dim_err)}

            successful = sum(1 for v in justifications.values() if "error" not in v)
            logger.info("evidence_agent_complete", ticker=ticker, successful=successful)
            return {
                "evidence_justifications": {
                    "company_id":     ticker,
                    "justifications": justifications,
                    "total_evidence": raw_count,
                },
                "messages": [_msg("evidence_agent",
                    f"Evidence justifications complete for {ticker}: "
                    f"{successful}/{len(_ALL_DIMENSIONS)} dimensions justified. "
                    f"{raw_count} raw evidence items retrieved.")],
            }
        except Exception as e:
            logger.error("evidence_agent_failed", ticker=ticker, error=str(e))
            return {
                "evidence_justifications": {
                    "company_id": ticker, "justifications": {}, "error": str(e)},
                "messages": [_msg("evidence_agent",
                    f"Evidence agent failed for {ticker}: {e}")],
            }

evidence_agent = EvidenceAgent()


# ── Agent 4 — Value Creation ──────────────────────────────────────────────────

class ValueAgent:
    async def plan(self, state: DueDiligenceState) -> Dict[str, Any]:
        ticker  = state["company_id"]
        logger.info("value_agent_started", ticker=ticker)
        scoring = state.get("scoring_result") or {}
        gap_dims: List[str] = scoring.get("gaps", [])
        if not gap_dims:
            dim_scores = scoring.get("dimension_scores", {})
            gap_dims = (
                sorted(dim_scores, key=lambda d: dim_scores[d])[:3]
                if dim_scores else _ALL_DIMENSIONS[:3]
            )
        logger.info("value_agent_gap_dims", ticker=ticker, gaps=gap_dims)

        gap_analysis: Dict[str, Any] = {}
        initiatives:  List[Dict]     = []
        quick_wins:   List[str]      = []

        try:
            async with get_client() as client:
                raw_gap = await client.call_tool(
                    "run_gap_analysis", {"company_id": ticker, "target_org_air": 80.0})
                gap_result = _unwrap(raw_gap)              # ← FIX

                entry_score = scoring.get("org_air", 50.0)
                h_r_score   = scoring.get("hr_score", 50.0)
                raw_ebitda = await client.call_tool(
                    "project_ebitda_impact", {
                        "company_id":   ticker,
                        "entry_score":  entry_score,
                        "target_score": 80.0,
                        "h_r_score":    h_r_score,
                    })
                ebitda_result = _unwrap(raw_ebitda)        # ← FIX
                requires_ebitda_approval = ebitda_result.get("requires_approval", False)

                for dimension in gap_dims:
                    raw_just = await client.call_tool(
                        "get_justification", {"ticker": ticker, "dimension": dimension})
                    result = _unwrap(raw_just)             # ← FIX
                    if "error" in result:
                        continue
                    score = result.get("score", 0)
                    gaps  = result.get("gaps", [])
                    gap_analysis[dimension] = {
                        "current_score": score,
                        "gaps":          gaps,
                        "summary":       result.get("summary", ""),
                    }
                    initiatives.append({
                        "dimension":       dimension,
                        "initiative":      (
                            f"Improve {dimension.replace('_', ' ')} — "
                            f"address: {gaps[0] if gaps else 'identified gaps'}"),
                        "timeline_days":   90,
                        "expected_uplift": "+10–15 points",
                        "owner":           "Portfolio Operations",
                    })
                    if gaps:
                        quick_wins.append(f"{dimension}: {gaps[0]}")

            value_creation_plan = {
                "company_id": ticker,
                "gap_analysis": {
                    "priority_dimensions": gap_dims,
                    "dimension_detail":    gap_analysis,
                    "initiatives":         initiatives,
                    "quick_wins":          quick_wins[:3],
                    "run_gap_analysis":    gap_result,
                    "projected_ebitda":    ebitda_result,
                },
            }

            ebitda_base = ebitda_result.get("scenarios", {}).get("base", "?")
            msg = (
                f"Value-creation plan complete for {ticker}: "
                f"{len(initiatives)} initiatives across {len(gap_dims)} priority dimensions. "
                f"Projected EBITDA impact: {ebitda_base}."
            )
            if requires_ebitda_approval:
                msg += f" EBITDA {ebitda_base} > 5% — HITL required."

            logger.info("value_agent_complete", ticker=ticker, initiatives=len(initiatives))

            updates: Dict[str, Any] = {
                "value_creation_plan": value_creation_plan,
                "messages": [_msg("value_creator", msg)],
            }
            if requires_ebitda_approval:
                updates["requires_approval"] = True
                updates["approval_reason"]   = (
                    state.get("approval_reason") or
                    f"EBITDA {ebitda_base} > 5% — requires partner approval")
                updates["approval_status"] = "pending"
            return updates

        except Exception as e:
            logger.error("value_agent_failed", ticker=ticker, error=str(e))
            return {
                "value_creation_plan": {
                    "company_id": ticker, "gap_analysis": {}, "error": str(e)},
                "messages": [_msg("value_creator",
                    f"Value agent failed for {ticker}: {e}")],
            }

value_agent = ValueAgent()