from __future__ import annotations

import structlog
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

import httpx

from app.models.enums import Dimension, ScoreLevel
from app.models.scoring import DimensionMapping, RubricCriteria, SignalContribution
from app.services.shared.constants import RUBRIC_KEYWORDS, get_sector_weights

logger = structlog.get_logger(__name__)



@dataclass
class DimensionScore:

    dimension:           Dimension
    score:               Decimal
    confidence:          Decimal                    = Decimal("0.85")
    contributions:       List[SignalContribution]   = field(default_factory=list)
    total_weight:        Decimal                    = Decimal("1.0")
    method:              str                        = "api"
    # CS4 fields
    level:               Optional[ScoreLevel]       = None
    confidence_interval: Optional[Tuple[float, float]] = None
    evidence_count:      int                        = 0
    last_updated:        str                        = ""


@dataclass
class CompanyAssessment:
    company_id:           str
    assessment_date:      str
    vr_score:             float
    hr_score:             float
    synergy_score:        float
    org_air_score:        float
    confidence_interval:  Tuple[float, float]
    dimension_scores:     Dict[Dimension, DimensionScore]
    talent_concentration: float
    position_factor:      float
    evidence_count:       float

class CS3Client:

    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url.rstrip("/")
        self._client = httpx.AsyncClient(timeout=120.0)

    async def __aenter__(self) -> "CS3Client":
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()

    async def close(self) -> None:
        await self._client.aclose()


    async def get_assessment(self, company_id: str) -> CompanyAssessment:
        """
        Fetch the full Org-AI-R assessment for a company.
        GET /api/v1/scoring/companies/{company_id}/org-air
        """
        url = f"{self.base_url}/api/v1/scoring/companies/{company_id}/org-air"
        logger.info("cs3_get_assessment", company_id=company_id)

        resp = await self._client.get(url)
        resp.raise_for_status()
        data = resp.json()

        vr_score = float(data.get("vr_score", 0.0))

        return CompanyAssessment(
            company_id=company_id,
            assessment_date=data.get("assessment_date", ""),
            vr_score=vr_score,
            hr_score=float(data.get("hr_score", 0.0)),
            synergy_score=float(data.get("synergy_score", 0.0)),
            org_air_score=float(data.get("org_air_score", data.get("final_score", 0.0))),
            confidence_interval=(
                float(data.get("ci_lower", max(0.0, vr_score - 5))),
                float(data.get("ci_upper", min(100.0, vr_score + 5))),
            ),
            dimension_scores=self._parse_dimension_scores(
                data.get("dimension_scores", {})
            ),
            talent_concentration=float(data.get("talent_concentration", 0.0)),
            position_factor=float(data.get("position_factor", 0.0)),
            evidence_count=float(data.get("evidence_count", 0.0)),
        )

    async def get_dimension_score(
        self,
        company_id: str,
        dimension: Dimension,
    ) -> DimensionScore:
        """
        Fetch a single dimension score for a company.
        GET /api/v1/scoring/companies/{company_id}/dimensions
        """
        url = f"{self.base_url}/api/v1/scoring/companies/{company_id}/dimensions"
        logger.info("cs3_get_dimension", company_id=company_id,
                    dimension=dimension.value)

        resp = await self._client.get(url)
        resp.raise_for_status()
        data = resp.json()

        scores = self._parse_dimension_scores(data.get("dimension_scores", {}))
        if dimension not in scores:
            raise ValueError(
                f"Dimension '{dimension.value}' not found in CS3 response "
                f"for company '{company_id}'"
            )
        return scores[dimension]

    async def get_rubric(
        self,
        dimension: Dimension,
        level: Optional[ScoreLevel] = None,
    ) -> List[RubricCriteria]:
        """
        Return rubric criteria for a dimension from RUBRIC_KEYWORDS.
        No HTTP call — rubric definitions are local constants.
        """
        rubric_dict = RUBRIC_KEYWORDS.get(dimension.value, {})
        if not rubric_dict:
            return []

        level_order = [
            ScoreLevel.LEVEL_5, ScoreLevel.LEVEL_4, ScoreLevel.LEVEL_3,
            ScoreLevel.LEVEL_2, ScoreLevel.LEVEL_1,
        ]

        results: List[RubricCriteria] = []
        for score_level in level_order:
            if level is not None and score_level != level:
                continue
            keywords = rubric_dict.get(score_level.value)
            if keywords is None:
                continue
            results.append(RubricCriteria(
                level=score_level,
                keywords=list(keywords),
                min_keyword_matches=1,
                quantitative_threshold=0.0,
            ))

        logger.info(
            "cs3_get_rubric",
            dimension=dimension.value,
            level=level.value if level else "all",
            criteria_returned=len(results),
        )
        return results


    def _parse_dimension_scores(
        self, raw: dict
    ) -> Dict[Dimension, DimensionScore]:
        result: Dict[Dimension, DimensionScore] = {}
        for dim_str, dim_data in raw.items():
            try:
                dim = Dimension(dim_str)
            except ValueError:
                logger.warning("cs3_unknown_dimension", dim=dim_str)
                continue
            if isinstance(dim_data, (int, float)):
                dim_data = {"score": float(dim_data)}
            result[dim] = self._parse_single_dimension(dim, dim_data)
        return result

    @staticmethod
    def _parse_single_dimension(
        dimension: Dimension, dim_data: dict
    ) -> DimensionScore:
        if isinstance(dim_data, (int, float)):
            dim_data = {"score": float(dim_data)}

        score = float(dim_data.get("score", 0.0))
        ci_margin = score * 0.07

        return DimensionScore(
            dimension=dimension,
            score=Decimal(str(score)),
            confidence=Decimal("0.85"),
            contributions=[],
            total_weight=Decimal("1.0"),
            method="api",
            level=ScoreLevel.from_score(score),
            confidence_interval=(
                float(dim_data.get("ci_lower", max(0.0, score - ci_margin))),
                float(dim_data.get("ci_upper", min(100.0, score + ci_margin))),
            ),
            evidence_count=dim_data.get("contribution_count", 0),
            last_updated=dim_data.get("last_updated", ""),
        )