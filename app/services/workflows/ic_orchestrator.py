"""
IC Meeting Prep Workflow 

Orchestrates the full IC meeting package:
  1. Fetch company context from CS1
  2. Fetch assessment from CS3
  3. Generate justification for each dimension (calls existing generate_justification())
  4. Use _identify_strengths() and _assess_risks()
  5. Return ICMeetingPackage
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional

import structlog

from app.models.enums import Dimension
from app.services.generation.generator import ScoreJustification
from app.services.integration.cs1_company_service import CS1CompanyService, CompanyContext
from app.services.integration.cs3_client import CS3Client, CompanyAssessment
from app.services.justification.generate_justification import generate_justification
from app.services.retrieval.hybrid import HybridRetriever
from app.services.workflows.ic_strengths_risks import _assess_risks, _identify_strengths

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Output dataclass
# ---------------------------------------------------------------------------

@dataclass
class ICMeetingPackage:
    """Complete IC meeting preparation package."""
    company:                  CompanyContext
    assessment:               CompanyAssessment
    dimension_justifications: Dict[str, ScoreJustification]

    executive_summary:  str
    key_strengths:      List[str]
    key_risks:          List[str]
    recommendation:     str

    generated_at:           str
    total_evidence_count:   int
    avg_evidence_strength:  str


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

class ICOrchestrator:
    """
    Prepares a complete IC meeting package for a company.

    Shared HybridRetriever is injected so the same ChromaDB
    connection is used across justification calls.
    """

    STRENGTH_SCORES = {"strong": 3, "moderate": 2, "weak": 1}

    def __init__(self, retriever: HybridRetriever) -> None:
        self.retriever  = retriever
        self.cs1        = CS1CompanyService()
        self.cs3        = CS3Client()
        self.logger     = logger.bind(workflow="ic_orchestrator")

    async def prepare_meeting(
        self,
        ticker:             str,
        focus_dimensions:   Optional[List[Dimension]] = None,
    ) -> ICMeetingPackage:
        """
        Generate a complete IC meeting package for a ticker.

        Args:
            ticker:            Company ticker e.g. "JPM"
            focus_dimensions:  Subset of dimensions to justify.
                               Defaults to all 7.
        """
        if focus_dimensions is None:
            focus_dimensions = list(Dimension)

        self.logger.info("ic_prep_started", ticker=ticker,
                         dimensions=[d.value for d in focus_dimensions])

        # Step 1: Company context from CS1
        async with CS1CompanyService() as cs1:
            company = await cs1.get_company_context(ticker)

        if company is None:
            raise ValueError(f"Company not found in CS1 for ticker: {ticker}")

        self.logger.info("cs1_fetched", ticker=ticker, sector=company.sector)

        # Step 2: Assessment from CS3
        assessment = await self.cs3.get_assessment(company.company_id)
        self.logger.info("cs3_assessment_fetched", ticker=ticker,
                         org_air=assessment.org_air_score)

        # Step 3: Generate justification per dimension
        justifications: Dict[str, ScoreJustification] = {}

        for dimension in focus_dimensions:
            dim_name = dimension.value
            self.logger.info("generating_justification", ticker=ticker, dimension=dim_name)

            try:
                # Fetch rubric for this dimension's current level
                dim_score   = assessment.dimension_scores.get(dimension)
                rubric_list = await self.cs3.get_rubric(dimension)

                # Pick the rubric entry matching the current score level
                rubric      = next(
                    (r for r in rubric_list if r.level == dim_score.level),
                    rubric_list[0] if rubric_list else None,
                )
                rubric_criteria = ", ".join(rubric.keywords) if rubric else ""
                rubric_keywords = rubric.keywords       if rubric else []

                justification = await generate_justification(
                    company_id=       company.company_id,
                    dimension=        dim_name,
                    score=            float(dim_score.score),
                    level=            dim_score.level,
                    level_name=       dim_score.level.name_label,
                    rubric_criteria=  rubric_criteria,
                    rubric_keywords=  rubric_keywords,
                    retriever=        self.retriever,
                )
                justifications[dim_name] = justification

            except Exception as exc:
                import traceback as _tb
                self.logger.error(
                    "justification_failed",
                    ticker=ticker,
                    dimension=dim_name,
                    error=str(exc),
                    traceback=_tb.format_exc(),
                )
                # Still include the dimension with CS3 score data so the
                # response is not empty — LLM-generated fields will be blank
                fallback = ScoreJustification(
                    company_id=company.company_id,
                    dimension=dim_name,
                )
                fallback.score      = float(dim_score.score)
                fallback.level      = int(dim_score.level) if dim_score.level else 0
                fallback.level_name = dim_score.level.name_label if dim_score.level else ""
                fallback.summary    = f"[Justification unavailable: {exc}]"
                justifications[dim_name] = fallback

        self.logger.info("justifications_complete", ticker=ticker,
                         count=len(justifications))

        # Step 4: Strengths and risks (Member A)
        strengths = _identify_strengths(assessment, justifications)
        risks     = _assess_risks(assessment, justifications)

        # Step 5: Executive summary + recommendation
        summary        = self._build_summary(company, assessment, justifications)
        recommendation = self._build_recommendation(assessment, strengths)

        # Step 6: Stats
        total_evidence = sum(
            len(j.cited_evidence) for j in justifications.values()
        )
        avg_strength = self._avg_strength(justifications)

        self.logger.info(
            "ic_prep_complete",
            ticker=ticker,
            recommendation=recommendation,
            total_evidence=total_evidence,
            avg_strength=avg_strength,
        )

        return ICMeetingPackage(
            company=                  company,
            assessment=               assessment,
            dimension_justifications= justifications,
            executive_summary=        summary,
            key_strengths=            strengths,
            key_risks=                risks,
            recommendation=           recommendation,
            generated_at=             datetime.now(timezone.utc).isoformat(),
            total_evidence_count=     total_evidence,
            avg_evidence_strength=    avg_strength,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _build_summary(
        self,
        company:        CompanyContext,
        assessment:     CompanyAssessment,
        justifications: Dict[str, ScoreJustification],
    ) -> str:
        strong_dims = [
            d for d, j in justifications.items() if j.level >= 4
        ]
        weak_dims = [
            d for d, j in justifications.items() if j.level <= 2
        ]

        summary = (
            f"{company.name} ({company.ticker}) scores "
            f"{assessment.org_air_score:.0f} on Org-AI-R "
            f"({assessment.confidence_interval[0]:.0f}"
            f"-{assessment.confidence_interval[1]:.0f} 95% CI). "
            f"V^R={assessment.vr_score:.0f}, H^R={assessment.hr_score:.0f}. "
        )

        if strong_dims:
            summary += f"Strengths in {', '.join(strong_dims[:2])}. "

        if weak_dims:
            summary += f"Gaps in {', '.join(weak_dims[:2])}. "

        summary += f"Position factor: {assessment.position_factor:+.2f} vs sector peers."
        return summary

    def _build_recommendation(
        self,
        assessment: CompanyAssessment,
        strengths:  List[str],
    ) -> str:
        score = assessment.org_air_score
        if score >= 60 and len(strengths) >= 2:
            return "PROCEED — Strong AI readiness with solid evidence base"
        elif score >= 50:
            return "PROCEED WITH CAUTION — Moderate AI readiness, gaps addressable"
        return "FURTHER DILIGENCE — Significant AI capability gaps identified"

    def _avg_strength(
        self, justifications: Dict[str, ScoreJustification]
    ) -> str:
        if not justifications:
            return "weak"
        total = sum(
            self.STRENGTH_SCORES.get(j.evidence_strength, 1)
            for j in justifications.values()
        )
        avg = total / len(justifications)
        if avg >= 2.5:
            return "strong"
        elif avg >= 1.5:
            return "moderate"
        return "weak"