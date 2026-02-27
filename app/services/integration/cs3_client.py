from __future__ import annotations
import structlog
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import httpx
from app.models.enums import Dimension, ScoreLevel
from app.models.scoring import RubricCriteria, DimensionScore
from app.services.shared.constants import RUBRIC_KEYWORDS, get_sector_weights

logger = structlog.get_logger(__name__)


@dataclass
class CompanyAssessment:
    company_id:          str
    assessment_date:     str
    vr_score:            float
    hr_score:            float
    synergy_score:       float
    org_air_score:       float
    confidence_interval: Tuple[float, float]
    dimension_scores:    Dict[Dimension, DimensionScore]
    talent_concentration: float
    position_factor:      float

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
        Calls: GET /api/v1/scoring/companies/{company_id}/org-air
        """
        url = f"{self.base_url}/api/v1/scoring/companies/{company_id}/org-air"
        logger.info("cs3_get_assessment", company_id=company_id)

        resp = await self._client.get(url)
        resp.raise_for_status()
        data = resp.json()

        dimension_scores = self._parse_dimension_scores(
            data.get("dimension_scores", {})
        )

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
            dimension_scores=dimension_scores,
            talent_concentration=float(data.get("talent_concentration", 0.0)),
            position_factor=float(data.get("position_factor", 0.0)),
        )

    async def get_dimension_score(
        self,
        company_id: str,
        dimension: Dimension,
    ) -> DimensionScore:
        """
        Fetch a single dimension score for a company.
        Calls: GET /api/v1/scoring/companies/{company_id}/dimensions
        """
        url = f"{self.base_url}/api/v1/scoring/companies/{company_id}/dimensions"
        logger.info("cs3_get_dimension", company_id=company_id,
                    dimension=dimension.value)

        resp = await self._client.get(url)
        resp.raise_for_status()
        data = resp.json()

        dim_data = data.get("dimension_scores", {}).get(dimension.value)
        if dim_data is None:
            raise ValueError(
                f"Dimension '{dimension.value}' not found in CS3 response "
                f"for company '{company_id}'"
            )

        return self._parse_single_dimension(dimension, dim_data)

    async def get_rubric(
        self,
        dimension: Dimension,
        level: Optional[ScoreLevel] = None,
    ) -> List[RubricCriteria]:
        """
        Return rubric criteria for a dimension from constants.py RUBRICS.

        Reads from RUBRICS (constants.py) — no HTTP call needed since rubric
        definitions are already local. When CS3 exposes a /rubrics endpoint,
        swap this implementation.

        Args:
            dimension: Which dimension.
            level:     Specific level (None = all 5 levels returned).
        """
        # RUBRIC_KEYWORDS is keyed by dimension string value e.g. "data_infrastructure"
        rubric_dict = RUBRIC_KEYWORDS.get(dimension.value, {})

        results: List[RubricCriteria] = []

        level_order = [
            ScoreLevel.LEVEL_5, ScoreLevel.LEVEL_4, ScoreLevel.LEVEL_3,
            ScoreLevel.LEVEL_2, ScoreLevel.LEVEL_1,
        ]

        for score_level in level_order:
            if level is not None and score_level != level:
                continue

            # RUBRICS keys are ScoreLevel instances from app/models/scoring.py
            # Match by .value (int 1-5) to stay decoupled from class identity
            criteria = next(
                (v for k, v in rubric_dict.items()
                 if getattr(k, "value", k) == score_level.value),
                None,
            )
            if criteria is None:
                continue

            # criteria is already a RubricCriteria from models/scoring.py — return as-is
            # but we re-wrap with the cs3_client's Dimension type for the caller
            results.append(RubricCriteria(
                level=criteria.level,
                keywords=list(criteria.keywords),
                min_keyword_matches=criteria.min_keyword_matches,
                quantitative_threshold=criteria.quantitative_threshold,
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
        """Convert raw dimension_scores dict from API response → typed objects."""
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
        """
        Build a DimensionScore from a raw dict.
        Reuses DimensionScore from app/models/scoring.py.
        ScoreLevel.from_score() is used to derive the level from the float score.
        """
        score = float(dim_data.get("score", 0.0))
        ci_margin = score * 0.07

        return DimensionScore(
            dimension=dimension,
            score=score,
            level=ScoreLevel.from_score(score),
            confidence_interval=(
                float(dim_data.get("ci_lower", max(0.0, score - ci_margin))),
                float(dim_data.get("ci_upper", min(100.0, score + ci_margin))),
            ),
            evidence_count=dim_data.get("contribution_count", 0),
            last_updated=dim_data.get("last_updated", ""),
        )