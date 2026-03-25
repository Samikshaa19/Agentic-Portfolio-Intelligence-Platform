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
        # Retriever is only required for get_justification(); other features degrade gracefully.
        try:
            self._retriever = HybridRetriever(persist_dir=chroma_dir)
        except Exception as e:
            logger.warning(
                "portfolio_data_service_retriever_unavailable",
                error=str(e),
                note="CS4 justification will be unavailable; all other features work normally.",
            )
            self._retriever = None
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
        if self._retriever is None:
            logger.warning("get_justification_unavailable_no_retriever", ticker=ticker, dimension=dimension)
            return None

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

    async def get_dimension_scores(self, ticker: str) -> Dict[str, float]:
        """
        Return flat {dimension_name: score} dict for a ticker.
        Convenience method used by Fund-AI-R calculator (Task 10.5).
        """
        assessment = await self.get_assessment(ticker)
        if assessment is None:
            return {}
        return {
            d.value: float(s.score)
            for d, s in assessment.dimension_scores.items()
        }

    async def get_fund_air_metrics(self, fund_id: str = "default"):
        """
        Return a FundMetrics object using real EV data.

        Resolution order per company:
          1. yfinance (public companies)
          2. CS1 revenue × sector multiple (private / new companies)
          3. Hardcoded fallback dict
          4. $100M default
        """
        from services.analytics.fund_air import fund_air_calculator
        from services.analytics.ev_provider import EnterpriseValueProvider

        # Step 1: load portfolio views from CS1-CS4
        views = await self.get_portfolio_view(fund_id)
        if not views:
            raise ValueError(f"No companies found for fund: {fund_id}")

        # Step 2: build provider with CS1 client so Tier 2 is available
        # for any new or private company not known to yfinance
        provider = EnterpriseValueProvider(cs1_client=self._cs1)
        ev_by_company_id = await provider.get_enterprise_values(views)

        # Step 3: calculate Fund-AI-R
        return fund_air_calculator.calculate_fund_metrics(
            fund_id=fund_id,
            companies=views,
            enterprise_values=ev_by_company_id,
        )
    
    # Internals 
    async def _build_company_view(
        self,
        company: CompanyContext,
        cs2: CS2Client,
    ) -> PortfolioCompanyView:
        """
        Assemble a PortfolioCompanyView from CS3 and CS2, concurrently:

          1. CS3 /org-air endpoint → all scores, CI, dimension_scores, position_factor
          2. CS2 evidence API      → evidence list for evidence_count
        """
        logger.info("build_company_view_started", ticker=company.ticker, company_id=company.company_id)

        # Fan out: CS3 assessment + CS2 evidence
        cs3_task      = asyncio.create_task(self._cs3.get_assessment(company.company_id))
        evidence_task = asyncio.create_task(cs2.get_evidence(company.company_id))

        cs3_assessment, evidence = await asyncio.gather(
            cs3_task, evidence_task,
            return_exceptions=True,
        )

        # ── Handle CS3 assessment failure ──
        if isinstance(cs3_assessment, Exception):
            logger.error("cs3_assessment_failed", ticker=company.ticker, error=str(cs3_assessment))
            raise cs3_assessment

        # ── Handle evidence fetch failure ──
        if isinstance(evidence, Exception):
            logger.warning("evidence_fetch_failed", ticker=company.ticker, error=str(evidence))
            evidence = []

        # ── Extract all scores from CS3 assessment ──
        org_air = float(cs3_assessment.org_air_score)
        vr = float(cs3_assessment.vr_score)
        hr = float(cs3_assessment.hr_score)
        synergy = float(cs3_assessment.synergy_score)

        # ── Confidence interval from CS3 ──
        ci_lower, ci_upper = (
            cs3_assessment.confidence_interval
            if cs3_assessment.confidence_interval
            else (0.0, 0.0)
        )

        # ── Evidence count from CS3 (preferred) or CS2 evidence list length ──
        ev_count = (
            cs3_assessment.evidence_count
            if hasattr(cs3_assessment, 'evidence_count') and cs3_assessment.evidence_count is not None
            else (len(evidence) if isinstance(evidence, list) else 0)
        )

        # ── Dimension scores from CS3 ──
        dim_scores = {d.value: float(s.score) for d, s in cs3_assessment.dimension_scores.items()}

        # ── Entry score from CS3 position_factor ──
        entry_org_air = float(cs3_assessment.position_factor) if hasattr(cs3_assessment, 'position_factor') else org_air

        # ── Calculate delta since entry ──
        delta_since_entry = org_air - entry_org_air

        logger.info(
            "build_company_view_complete",
            ticker=company.ticker,
            org_air=org_air,
            entry_org_air=entry_org_air,
            delta=delta_since_entry,
            evidence_count=ev_count,
        )

        return PortfolioCompanyView(
            company_id=company.company_id,
            ticker=company.ticker,
            name=company.name,
            sector=company.sector,
            org_air=org_air,
            vr_score=vr,
            hr_score=hr,
            synergy_score=synergy,
            dimension_scores=dim_scores,
            confidence_interval=(ci_lower, ci_upper),
            entry_org_air=entry_org_air,
            delta_since_entry=delta_since_entry,
            evidence_count=ev_count,
        )

    async def _get_latest_assessment_row(self, company_id: str) -> Optional[Dict]:
        """
        Fetch the most recent assessment row from Snowflake for a company.

        Returns a dict with all numeric columns, or None if not found.
        Columns (from DESC TABLE ASSESSMENTS):
            final_score, v_r_score, hr_score, synergy_score,
            position_factor, talent_concentration, market_cap_percentile,
            evidence_count, confidence_level, sem, ci_lower, ci_upper,
            created_at
        """
        from app.services.snowflake import get_connection
        from app.config import get_settings

        settings = get_settings()
        conn = None
        cur = None
        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT
                    final_score,
                    v_r_score,
                    hr_score,
                    synergy_score,
                    position_factor,
                    talent_concentration,
                    market_cap_percentile,
                    evidence_count,
                    confidence_level,
                    sem,
                    ci_lower,
                    ci_upper,
                    created_at
                FROM {settings.SNOWFLAKE_DATABASE}.{settings.SNOWFLAKE_SCHEMA}.assessments
                WHERE company_id = %s
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (str(company_id),),
            )
            row = cur.fetchone()
            if row:
                return {
                    "final_score":           float(row[0])  if row[0]  is not None else None,
                    "v_r_score":             float(row[1])  if row[1]  is not None else None,
                    "hr_score":              float(row[2])  if row[2]  is not None else None,
                    "synergy_score":         float(row[3])  if row[3]  is not None else None,
                    "position_factor":       float(row[4])  if row[4]  is not None else None,
                    "talent_concentration":  float(row[5])  if row[5]  is not None else None,
                    "market_cap_percentile": float(row[6])  if row[6]  is not None else None,
                    "evidence_count":        int(row[7])    if row[7]  is not None else 0,
                    "confidence_level":      float(row[8])  if row[8]  is not None else None,
                    "sem":                   float(row[9])  if row[9]  is not None else None,
                    "ci_lower":              float(row[10]) if row[10] is not None else None,
                    "ci_upper":              float(row[11]) if row[11] is not None else None,
                    "created_at":            row[12],
                }
        except Exception as e:
            logger.warning(
                "assessment_row_fetch_failed",
                company_id=company_id,
                error=str(e),
            )
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()
        return None

    async def _get_entry_score(self, company_id: str) -> float:
        """
        Get entry Org-AI-R score for delta-since-entry calculation.

        Queries the Snowflake assessments table for the OLDEST row
        (ORDER BY created_at ASC) — that is the score at portfolio entry.
        Falls back to 45.0 (sector-average placeholder) if none exists.
        """
        from app.services.snowflake import get_connection
        from app.config import get_settings

        settings = get_settings()
        conn = None
        cur = None
        try:
            conn = get_connection()
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT final_score
                FROM {settings.SNOWFLAKE_DATABASE}.{settings.SNOWFLAKE_SCHEMA}.assessments
                WHERE company_id = %s
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (str(company_id),),
            )
            row = cur.fetchone()
            if row and row[0] is not None:
                return float(row[0])
        except Exception as e:
            logger.warning(
                "entry_score_fetch_failed",
                company_id=company_id,
                error=str(e),
            )
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()
        return 45.0  # Fallback: sector-average placeholder

    async def _resolve_company(self, ticker: str) -> Optional[CompanyContext]:
        """Resolve ticker → CompanyContext via CS1."""
        try:
            async with self._cs1 as cs1:
                return await cs1.get_company_context(ticker)
        except Exception as e:
            logger.error("resolve_company_failed", ticker=ticker, error=str(e))
            raise

_service: Optional[PortfolioDataService] = None


def get_portfolio_data_service(
    api_url: str = _DEFAULT_API_URL,
    chroma_dir: str = "./chroma_data",
) -> PortfolioDataService:
    """
    Return the singleton PortfolioDataService.
    Call this everywhere instead of constructing directly.

    PERFORMANCE NOTE (CS5):
    This singleton is expensive to initialize (~2-5s due to ChromaDB + ModelRouter).
    The Streamlit UI now stores this in session_state to persist across reruns.
    For non-Streamlit contexts (FastAPI, scripts), this module-level singleton works fine.
    """
    global _service
    if _service is None:
        logger.info("portfolio_data_service_creating_singleton", api_url=api_url, chroma_dir=chroma_dir)
        try:
            _service = PortfolioDataService(api_url=api_url, chroma_dir=chroma_dir)
            logger.info("portfolio_data_service_singleton_ready")
        except Exception as e:
            logger.error("portfolio_data_service_init_failed", error=str(e), chroma_dir=chroma_dir)
            raise RuntimeError(
                f"PortfolioDataService failed to initialize (chroma_dir='{chroma_dir}'): {e}"
            ) from e
    return _service


# Spec-compatible alias
# NOTE: This eager initialization is commented out to avoid loading ChromaDB on module import.
# Call get_portfolio_data_service() explicitly when needed.
# portfolio_data_service = get_portfolio_data_service()