"""
Unified Portfolio Data Service - Integrates CS1, CS2, CS3, CS4.

This is the ONLY way to get data for agents and dashboards.
ALL data comes from YOUR CS1-CS4 implementations.
"""
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
import asyncio
import structlog

# ── CS1: Company / industry data (app/services/integration/cs1_company_service.py)
from app.services.integration.cs1_company_service import (
    CS1CompanyService,
    CompanyContext,
)

# ── CS2: Evidence / signals (app/services/integration/cs2_client.py)
from app.services.integration.cs2_client import CS2Client, CS2Evidence

# ── CS3: Assessment / scoring (app/services/integration/cs3_client.py)
from app.services.integration.cs3_client import CS3Client, CompanyAssessment

# ── CS4: Score justification (app/services/justification/generate_justification.py)
from app.services.justification.generate_justification import generate_justification
from app.services.retrieval.hybrid import HybridRetriever
from app.services.llm.router import ModelRouter

logger = structlog.get_logger()

# ── Base URL for CS1-CS3 (all on the same FastAPI process) ────────────────────
_DEFAULT_API_URL = "http://localhost:8000"


@dataclass
class PortfolioCompanyView:
    """Complete view of a portfolio company assembled from CS1-CS4."""
    company_id: str
    ticker: str
    name: str
    sector: str
    org_air: float
    vr_score: float
    hr_score: float
    synergy_score: float
    dimension_scores: Dict[str, float]
    confidence_interval: Tuple[float, float]
    entry_org_air: float
    delta_since_entry: float
    evidence_count: int
    last_updated: datetime = field(default_factory=datetime.utcnow)


@dataclass
class CompanyScoreJustification:
    """Justification for a single dimension score (from CS4)."""
    company_id: str
    dimension: str
    score: float
    level: int
    level_name: str
    summary: str
    cited_evidence: List[Dict]
    gaps: List[str]
    evidence_strength: str


class PortfolioDataService:
    """
    Unified data service integrating CS1-CS4.

    CS1 → company / sector / portfolio list
    CS2 → evidence signals (job postings, patents, SEC, Glassdoor …)
    CS3 → org-air score, V^R, H^R, dimension scores, confidence interval
    CS4 → RAG-powered score justifications
    """

    def __init__(
        self,
        api_url: str = _DEFAULT_API_URL,
        chroma_dir: str = "./chroma_data",
    ):
        # CS1: company-service wrapper (uses /api/v1/companies internally)
        self._cs1 = CS1CompanyService(base_url=f"{api_url}/api/v1")

        # CS2: evidence client (uses /api/v1/signals internally)
        self._cs2 = CS2Client(base_url=api_url)

        # CS3: scoring client (uses /api/v1/scoring internally)
        self._cs3 = CS3Client(base_url=api_url)

        # CS4: shared retriever + router (expensive to construct — share them)
        self._retriever = HybridRetriever(persist_dir=chroma_dir)
        self._router = ModelRouter()

        logger.info(
            "portfolio_data_service_initialized",
            api_url=api_url,
            chroma_dir=chroma_dir,
        )

    # Public API 

    async def get_portfolio_view(
        self,
        fund_id: str = "default",
    ) -> List[PortfolioCompanyView]:
        """
        Load portfolio from CS1, scores from CS3, evidence counts from CS2.

        Steps:
          1. Fetch all companies from CS1
          2. For each company, concurrently fetch CS3 assessment + CS2 evidence
          3. Assemble a PortfolioCompanyView per company
        """
        logger.info("get_portfolio_view_started", fund_id=fund_id)

        # ── Step 1: CS1 company list ──
        logger.info("cs1_fetch_started", fund_id=fund_id)
        async with self._cs1 as cs1:
            portfolio_summary = await cs1.get_all_companies()
        companies: List[CompanyContext] = portfolio_summary.companies
        logger.info("cs1_fetch_complete", company_count=len(companies), tickers=[c.ticker for c in companies])

        if not companies:
            logger.warning("no_companies_found", fund_id=fund_id)
            return []

        # ── Step 2: concurrent view build per company ──
        logger.info("company_views_build_started", count=len(companies))
        async with self._cs2 as cs2:
            tasks = [self._build_company_view(company, cs2) for company in companies]
            views = await asyncio.gather(*tasks, return_exceptions=True)

        # ── Step 3: filter failures ──
        result = []
        for company, view in zip(companies, views):
            if isinstance(view, Exception):
                logger.error("company_view_failed", ticker=company.ticker, error=str(view))
            else:
                result.append(view)
                logger.info(
                    "company_view_built",
                    ticker=view.ticker,
                    org_air=view.org_air,
                    delta=view.delta_since_entry,
                    evidence_count=view.evidence_count,
                )

        logger.info("get_portfolio_view_complete", total=len(companies), loaded=len(result), failed=len(companies) - len(result))
        return result

    async def get_company_view(self, ticker: str) -> Optional[PortfolioCompanyView]:
        """
        Get a single company's full view.
        Used by MCP tools that need one company at a time.
        """
        logger.info("get_company_view_started", ticker=ticker)
        async with self._cs1 as cs1:
            company = await cs1.get_company_context(ticker)

        if company is None:
            logger.warning("company_not_found", ticker=ticker)
            return None

        logger.info("cs1_company_resolved", ticker=ticker, company_id=company.company_id, sector=company.sector)

        async with self._cs2 as cs2:
            view = await self._build_company_view(company, cs2)

        logger.info("get_company_view_complete", ticker=ticker, org_air=view.org_air, delta=view.delta_since_entry)
        return view

    async def get_assessment(self, ticker: str) -> Optional[CompanyAssessment]:
        """
        Return raw CS3 assessment for a ticker.
        Used by MCP scoring tool and supervisor agent.
        """
        logger.info("get_assessment_started", ticker=ticker)
        company = await self._resolve_company(ticker)
        if company is None:
            return None

        try:
            assessment = await self._cs3.get_assessment(company.company_id)
            logger.info(
                "get_assessment_complete",
                ticker=ticker,
                org_air=assessment.org_air_score,
                vr=assessment.vr_score,
                hr=assessment.hr_score,
                dim_count=len(assessment.dimension_scores),
            )
            return assessment
        except Exception as e:
            logger.error("get_assessment_failed", ticker=ticker, error=str(e))
            return None

    async def get_evidence(
        self,
        ticker: str,
        dimension: str = "all",
        limit: int = 10,
    ) -> List[CS2Evidence]:
        """
        Fetch evidence items for a company from CS2.
        Used by MCP evidence tool and dashboard evidence panel.
        """
        logger.info("get_evidence_started", ticker=ticker, dimension=dimension, limit=limit)
        async with self._cs2 as cs2:
            try:
                evidence = await cs2.get_evidence_by_ticker(ticker)
                logger.info("cs2_evidence_fetched", ticker=ticker, raw_count=len(evidence))

                if dimension != "all":
                    before = len(evidence)
                    evidence = [
                        e for e in evidence
                        if e.signal_category.value == dimension
                        or e.source_type.value == dimension
                    ]
                    logger.info("evidence_filtered", ticker=ticker, dimension=dimension, before=before, after=len(evidence))

                result = evidence[:limit]
                logger.info("get_evidence_complete", ticker=ticker, returned=len(result))
                return result
            except Exception as e:
                logger.error("get_evidence_failed", ticker=ticker, error=str(e))
                return []

    async def get_justification(
        self,
        ticker: str,
        dimension: str,
    ) -> Optional[CompanyScoreJustification]:
        """
        Generate a CS4 RAG justification for one dimension score.
        Used by MCP justification tool and dashboard justify panel.
        """
        company = await self._resolve_company(ticker)
        if company is None:
            return None

        try:
            assessment = await self._cs3.get_assessment(company.company_id)
            dim_score = assessment.dimension_scores.get(
                __import__("app.models.enums", fromlist=["Dimension"]).Dimension(dimension)
            )
            if dim_score is None:
                logger.warning("dimension_not_found", ticker=ticker, dimension=dimension)
                return None

            from app.models.enums import ScoreLevel
            level = ScoreLevel.from_score(float(dim_score.score))

            # Fetch rubric keywords from CS3 local constants
            rubric_list = await self._cs3.get_rubric(
                __import__("app.models.enums", fromlist=["Dimension"]).Dimension(dimension)
            )
            rubric = next(
                (r for r in rubric_list if r.level == level), rubric_list[0] if rubric_list else None
            )
            rubric_keywords = rubric.keywords if rubric else []
            rubric_criteria = ", ".join(rubric_keywords)

            justification = await generate_justification(
                company_id=company.company_id,
                dimension=dimension,
                score=float(dim_score.score),
                level=level.value,
                level_name=level.name_label,
                rubric_criteria=rubric_criteria,
                rubric_keywords=rubric_keywords,
                retriever=self._retriever,
            )

            return CompanyScoreJustification(
                company_id=company.company_id,
                dimension=dimension,
                score=float(dim_score.score),
                level=level.value,
                level_name=level.name_label,
                summary=justification.summary,
                cited_evidence=[
                    {
                        "doc_id": e.doc_id,
                        "source": e.source,
                        "content": e.content[:300],
                        "keywords_matched": e.keywords_matched,
                        "relevance_score": e.relevance_score,
                    }
                    for e in justification.cited_evidence
                ],
                gaps=justification.gaps,
                evidence_strength=justification.evidence_strength,
            )

        except Exception as e:
            logger.error(
                "get_justification_failed",
                ticker=ticker,
                dimension=dimension,
                error=str(e),
            )
            return None
