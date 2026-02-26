"""
CS2 Evidence Collection client for CS4 RAG pipeline.
File: app/services/integration/cs2_client.py

PURPOSE:
    Fetches signals from your CS3 API and converts them into CS2Evidence
    objects ready for ChromaDB indexing and hybrid search.

YOUR CS3 ENDPOINTS USED:
    GET  /api/v1/signals/companies/{company_id}         -> paginated signals
    GET  /api/v1/signals/companies/{company_id}/summary -> composite scores
    GET  /api/v1/companies                              -> ticker lookup

YOUR ENUMS (app/models/enums.py):
    SignalSource:   linkedin, indeed, LinkedIn_Indeed, glassdoor,
                    company_website, tech_stack_scrape, google_patents,
                    sec_item_1_business, sec_item_1a_risk_factors,
                    sec_item_7_mda, board_composition
    SignalCategory: technology_hiring, innovation_activity, digital_presence,
                    leadership_signals, ai_governance, use_case_portfolio, culture
    Dimension:      data_infrastructure, ai_governance, technology_stack,
                    talent_skills, leadership_vision, use_case_portfolio,
                    culture_change

VERIFIED AGAINST:
    - app/models/enums.py
    - app/models/signal.py (ExternalSignal fields)
    - app/services/signal_service.py (get_signals_for_company response shape)
    - Actual metadata keys from all 9 signal types for JPM + CAT
"""

from __future__ import annotations

import httpx
import structlog
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

logger = structlog.get_logger()


# ---------------------------------------------------------------------------
# SourceType — CS4-only concept, maps physical source → label for ChromaDB
# ---------------------------------------------------------------------------

class SourceType(str, Enum):
    """
    CS4 source type labels for ChromaDB metadata filtering.
    Not in your CS3 — this is CS4-only.
    Maps from your SignalSource enum (app/models/enums.py).
    """
    SEC_10K_ITEM_1     = "sec_10k_item_1"
    SEC_10K_ITEM_1A    = "sec_10k_item_1a"
    SEC_10K_ITEM_7     = "sec_10k_item_7"
    JOB_POSTING        = "job_posting"
    PATENT_USPTO       = "patent_uspto"
    GLASSDOOR_REVIEW   = "glassdoor_review"
    BOARD_PROXY_DEF14A = "board_proxy_def14a"
    LEADERSHIP         = "leadership_signals"
    DIGITAL_PRESENCE   = "digital_presence"
    AI_GOVERNANCE      = "ai_governance"
    USE_CASE_PORTFOLIO = "use_case_portfolio"
    UNKNOWN            = "unknown"

    @classmethod
    def from_signal_source(cls, source_value: str) -> "SourceType":
        """
        Map SignalSource.value → SourceType.
        Covers all 11 values in your app/models/enums.py SignalSource,
        plus SignalCategory values as fallback.
        Note: company_website alone maps to DIGITAL_PRESENCE.
              When paired with category=leadership_signals, _resolve_source()
              intercepts it before this method is called.
        """
        _map = {
            # --- app/models/enums.py SignalSource values ---
            "linkedin":                 cls.JOB_POSTING,
            "indeed":                   cls.JOB_POSTING,
            "linkedin_indeed":          cls.JOB_POSTING,
            "glassdoor":                cls.GLASSDOOR_REVIEW,
            "company_website":          cls.LEADERSHIP,          # always leadership pipeline
            "tech_stack_scrape":        cls.DIGITAL_PRESENCE,
            "google_patents":           cls.PATENT_USPTO,
            "sec_item_1_business":      cls.SEC_10K_ITEM_1,
            "sec_item_1a_risk_factors": cls.SEC_10K_ITEM_1A,
            "sec_item_7_mda":           cls.SEC_10K_ITEM_7,
            "board_composition":        cls.BOARD_PROXY_DEF14A,
            # --- app/models/enums.py SignalCategory values (fallback) ---
            "technology_hiring":        cls.JOB_POSTING,
            "innovation_activity":      cls.PATENT_USPTO,
            "digital_presence":         cls.DIGITAL_PRESENCE,
            "leadership_signals":       cls.LEADERSHIP,
            "ai_governance":            cls.AI_GOVERNANCE,
            "use_case_portfolio":       cls.USE_CASE_PORTFOLIO,
            "culture":                  cls.GLASSDOOR_REVIEW,
        }
        return _map.get(source_value.lower(), cls.UNKNOWN)


# ---------------------------------------------------------------------------
# SignalCategory — exact mirror of your CS3 enum (app/models/enums.py)
# ---------------------------------------------------------------------------

class SignalCategory(str, Enum):
    """
    Exact mirror of your CS3 SignalCategory enum (app/models/enums.py).
    Same values, same meaning — no invented names.
    UNKNOWN added for CS4 safety only, never stored in CS3.
    """
    TECHNOLOGY_HIRING   = "technology_hiring"
    INNOVATION_ACTIVITY = "innovation_activity"
    DIGITAL_PRESENCE    = "digital_presence"
    LEADERSHIP_SIGNALS  = "leadership_signals"
    AI_GOVERNANCE       = "ai_governance"
    USE_CASE_PORTFOLIO  = "use_case_portfolio"
    CULTURE             = "culture"
    UNKNOWN             = "unknown"

    @classmethod
    def from_signal_source(cls, source_value: str) -> "SignalCategory":
        """
        Map SignalSource.value → SignalCategory.
        Uses your exact CS3 SignalCategory values.
        """
        _map = {
            # --- app/models/enums.py SignalSource values ---
            "linkedin":                 cls.TECHNOLOGY_HIRING,
            "indeed":                   cls.TECHNOLOGY_HIRING,
            "linkedin_indeed":          cls.TECHNOLOGY_HIRING,
            "glassdoor":                cls.CULTURE,
            "company_website":          cls.LEADERSHIP_SIGNALS,  # always leadership pipeline
            "tech_stack_scrape":        cls.DIGITAL_PRESENCE,
            "google_patents":           cls.INNOVATION_ACTIVITY,
            "sec_item_1_business":      cls.USE_CASE_PORTFOLIO,
            "sec_item_1a_risk_factors": cls.AI_GOVERNANCE,
            "sec_item_7_mda":           cls.LEADERSHIP_SIGNALS,
            "board_composition":        cls.AI_GOVERNANCE,
            # --- app/models/enums.py SignalCategory values (fallback) ---
            "technology_hiring":        cls.TECHNOLOGY_HIRING,
            "innovation_activity":      cls.INNOVATION_ACTIVITY,
            "digital_presence":         cls.DIGITAL_PRESENCE,
            "leadership_signals":       cls.LEADERSHIP_SIGNALS,
            "ai_governance":            cls.AI_GOVERNANCE,
            "use_case_portfolio":       cls.USE_CASE_PORTFOLIO,
            "culture":                  cls.CULTURE,
        }
        return _map.get(source_value.lower(), cls.UNKNOWN)


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class ExtractedEntity:
    """
    Structured entity pulled from signal metadata.
    Used by the justification generator for keyword matching.
    """
    entity_type: str       # "ai_skill", "sec_keyword", "patent_category", etc.
    text: str
    confidence: float      # 0-1
    attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CS2Evidence:
    """
    Single evidence item in CS4-spec format.
    Built from your ExternalSignal (app/models/signal.py).

    Key fields:
        content     — rich text paragraph for ChromaDB embedding
        source_type — CS4 physical source label (for filtering)
        signal_category — matches your CS3 SignalCategory exactly
        extracted_entities — structured facts for keyword matching
    """
    evidence_id: str
    company_id: str
    source_type: SourceType
    signal_category: SignalCategory
    content: str
    extracted_at: datetime
    confidence: float

    fiscal_year: Optional[int] = None
    source_url: Optional[str] = None
    raw_value: Optional[str] = None
    normalized_score: Optional[float] = None
    extracted_entities: List[ExtractedEntity] = field(default_factory=list)
    indexed_in_cs4: bool = False
    indexed_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _resolve_source(signal: Dict[str, Any]) -> str:
    """
    Pick the best source identifier from an ExternalSignal dict.
    Prefers source field. Falls back to category if source is unknown.
    company_website is no longer ambiguous — it always means leadership.
    """
    source_val   = signal.get("source", "unknown")
    category_val = signal.get("category", "unknown")

    if SourceType.from_signal_source(source_val) != SourceType.UNKNOWN:
        return source_val

    return category_val


def _build_content(signal: Dict[str, Any]) -> str:
    """
    Build a rich human-readable paragraph from an ExternalSignal dict.
    This text gets embedded into ChromaDB for semantic search.

    Metadata field names verified against actual pipeline outputs:
        JobSignalCollector    -> total_jobs, ai_jobs, ai_ratio, skills_found
        PatentSignalCollector -> ai_patent_count, recent_ai_patents,
                                 ai_categories, assignee, keyword_matches
        SECItem1Analyzer      -> keywords_matched (dict), section,
                                 total_keywords_found
        SECItem1AAnalyzer     -> keywords_matched (dict), section,
                                 total_keywords_found
        SECItem7Analyzer      -> keywords_matched (dict), section,
                                 total_keywords_found
        LeadershipCollector   -> executives_analyzed, ai_executives,
                                 tier, website_score, executive_details
        GlassdoorCollector    -> review_count, avg_rating,
                                 positive_keywords, negative_keywords
        BoardAnalyzer         -> total_board_members, ai_experts,
                                 score_breakdown, board_member_details
        TechSignalCollector   -> ai_technologies (list of dicts),
                                 categories_found
    """
    resolved    = _resolve_source(signal)
    source_type = SourceType.from_signal_source(resolved)
    raw_value   = signal.get("raw_value", "")
    score       = signal.get("normalized_score", 0)
    meta        = signal.get("metadata") or {}
    company_id  = signal.get("company_id", "")

    lines = [f"[{source_type.value.upper()}] Evidence for company {company_id}."]

    if raw_value:
        lines.append(f"Observation: {raw_value}.")

    # Job posting (linkedin / indeed / LinkedIn_Indeed)
    if source_type == SourceType.JOB_POSTING:
        total   = meta.get("total_jobs", meta.get("total_postings", ""))
        ai_jobs = meta.get("ai_jobs", "")
        ratio   = meta.get("ai_ratio", meta.get("ai_job_ratio", ""))
        skills  = meta.get("skills_found", meta.get("top_skills", []))
        if total:
            lines.append(f"Total job postings analyzed: {total}.")
        if ai_jobs:
            lines.append(f"AI/ML job postings: {ai_jobs}.")
        if ratio:
            lines.append(
                f"AI job ratio: {ratio:.2%}."
                if isinstance(ratio, float) else f"AI job ratio: {ratio}."
            )
        if skills:
            lines.append(f"Skills identified: {', '.join(str(s) for s in skills[:10])}.")

    # Patent (google_patents)
    elif source_type == SourceType.PATENT_USPTO:
        assignee   = meta.get("assignee", "")
        ai_patents = meta.get("ai_patent_count", meta.get("ai_patents", ""))
        recent     = meta.get("recent_ai_patents", "")
        categories = meta.get("ai_categories", [])
        if assignee:
            lines.append(f"Patent assignee: {assignee}.")
        if ai_patents:
            lines.append(f"AI-related patents filed: {ai_patents}.")
        if recent:
            lines.append(f"Recent AI patents (last year): {recent}.")
        if categories:
            lines.append(f"AI patent categories: {', '.join(categories)}.")

    # SEC signals (sec_item_1_business / sec_item_1a_risk_factors / sec_item_7_mda)
    # actual key is keywords_matched (dict of category -> [kw list])
    elif source_type in (
        SourceType.SEC_10K_ITEM_1,
        SourceType.SEC_10K_ITEM_1A,
        SourceType.SEC_10K_ITEM_7,
    ):
        keywords_matched  = meta.get("keywords_matched", {})
        all_kws           = [kw for kws in keywords_matched.values() for kw in kws]
        total_found       = meta.get("total_keywords_found", "")
        section           = meta.get("section", "")
        if section:
            lines.append(f"Section: {section}.")
        if all_kws:
            lines.append(f"AI keywords matched: {', '.join(str(k) for k in all_kws[:15])}.")
        if total_found:
            lines.append(f"Total keywords found: {total_found}.")

    # Glassdoor (glassdoor)
    elif source_type == SourceType.GLASSDOOR_REVIEW:
        reviews = meta.get("review_count", "")
        rating  = meta.get("avg_rating", "")
        pos_kw  = meta.get("positive_keywords", meta.get("positive_keywords_found", []))
        neg_kw  = meta.get("negative_keywords", meta.get("negative_keywords_found", []))
        if reviews:
            lines.append(f"Employee reviews analyzed: {reviews}.")
        if rating:
            lines.append(f"Average rating: {rating}.")
        if pos_kw:
            lines.append(f"Positive culture signals: {', '.join(str(k) for k in pos_kw[:8])}.")
        if neg_kw:
            lines.append(f"Negative culture signals: {', '.join(str(k) for k in neg_kw[:5])}.")

    # Board proxy (board_composition)
    elif source_type == SourceType.BOARD_PROXY_DEF14A:
        total_mem  = meta.get("total_board_members", "")
        ai_members = meta.get("tech_expertise_count", meta.get("ai_board_members", ""))
        keywords   = [
            kw
            for m in meta.get("board_member_details", [])
            for kw in m.get("ai_keywords_found", [])
        ]
        if total_mem:
            lines.append(f"Board members analyzed: {total_mem}.")
        if ai_members:
            lines.append(f"Board members with AI/tech background: {ai_members}.")
        if keywords:
            lines.append(f"Governance keywords matched: {', '.join(str(k) for k in keywords[:10])}.")

    # Tech stack (tech_stack_scrape)
    elif source_type == SourceType.DIGITAL_PRESENCE:
        techs = meta.get("ai_technologies", [])
        cats  = meta.get("categories_found", [])
        if techs:
            names = [t.get("name", str(t)) for t in techs]
            lines.append(f"AI technologies detected: {', '.join(names[:10])}.")
        if cats:
            lines.append(f"Technology categories: {', '.join(cats)}.")

    # Leadership (company_website + category=leadership_signals)
    elif source_type == SourceType.LEADERSHIP:
        executives = meta.get("executives_analyzed", "")
        ai_execs   = meta.get("ai_executives", "")
        tier       = meta.get("tier", "")
        website_score = meta.get("website_score", "")
        if executives:
            lines.append(f"Executives profiled: {executives}.")
        if ai_execs != "":
            lines.append(f"Executives with AI relevance: {ai_execs}.")
        if tier:
            lines.append(f"Leadership tier: {tier}.")
        if website_score != "":
            lines.append(f"Leadership website score: {website_score}.")

    lines.append(f"Signal score: {score:.1f}/100.")
    return " ".join(lines)


def _extract_entities(resolved_source: str, meta: Dict[str, Any]) -> List[ExtractedEntity]:
    """
    Pull structured entities from signal metadata.
    Field names verified against actual Snowflake metadata for JPM + CAT.
    """
    entities: List[ExtractedEntity] = []
    source_type = SourceType.from_signal_source(resolved_source)

    # Score components — present across most signal types
    for component, val in (
        meta.get("component_scores", meta.get("score_breakdown", {})) or {}
    ).items():
        entities.append(ExtractedEntity(
            entity_type="score_component",
            text=component,
            confidence=1.0,
            attributes={"value": float(val) if val is not None else 0.0},
        ))

    # Job posting → skills
    if source_type == SourceType.JOB_POSTING:
        for skill in meta.get("skills_found", []):
            entities.append(ExtractedEntity(
                entity_type="ai_skill", text=str(skill), confidence=0.9
            ))

    # SEC signals → keywords_matched (dict of category -> [kw list])
    elif source_type in (
        SourceType.SEC_10K_ITEM_1,
        SourceType.SEC_10K_ITEM_1A,
        SourceType.SEC_10K_ITEM_7,
    ):
        for category, kw_list in (meta.get("keywords_matched", {}) or {}).items():
            for kw in kw_list:
                entities.append(ExtractedEntity(
                    entity_type="sec_keyword",
                    text=str(kw),
                    confidence=0.9,
                    attributes={"category": category},
                ))

    # Patent → categories + keyword_matches
    elif source_type == SourceType.PATENT_USPTO:
        for cat in meta.get("ai_categories", []):
            entities.append(ExtractedEntity(
                entity_type="patent_category", text=str(cat), confidence=0.95
            ))
        for kw_cat, kw_list in (meta.get("keyword_matches", {}) or {}).items():
            for kw in kw_list:
                entities.append(ExtractedEntity(
                    entity_type="patent_keyword",
                    text=str(kw),
                    confidence=0.9,
                    attributes={"category": kw_cat},
                ))

    # Glassdoor → positive/negative keywords
    elif source_type == SourceType.GLASSDOOR_REVIEW:
        for kw in meta.get("positive_keywords", meta.get("positive_keywords_found", [])):
            entities.append(ExtractedEntity(
                entity_type="culture_positive", text=str(kw), confidence=0.8
            ))
        for kw in meta.get("negative_keywords", meta.get("negative_keywords_found", [])):
            entities.append(ExtractedEntity(
                entity_type="culture_negative", text=str(kw), confidence=0.8
            ))

    # Board proxy → ai_keywords_found per member + ai_experts
    elif source_type == SourceType.BOARD_PROXY_DEF14A:
        for member in (meta.get("board_member_details", []) or []):
            for kw in member.get("ai_keywords_found", []):
                entities.append(ExtractedEntity(
                    entity_type="board_ai_keyword",
                    text=str(kw),
                    confidence=0.85,
                    attributes={"member": member.get("name", "")},
                ))
        for expert in (meta.get("ai_experts", []) or []):
            entities.append(ExtractedEntity(
                entity_type="ai_board_member", text=str(expert), confidence=0.95
            ))

    # Tech stack → ai_technologies list of dicts
    elif source_type == SourceType.DIGITAL_PRESENCE:
        for tech in (meta.get("ai_technologies", []) or []):
            entities.append(ExtractedEntity(
                entity_type="ai_technology",
                text=tech.get("name", str(tech)),
                confidence=float(tech.get("confidence", 0.8)),
                attributes={"category": tech.get("category", "")},
            ))

    # Leadership → only AI-relevant executives (is_ai_relevant=True)
    elif source_type == SourceType.LEADERSHIP:
        for exec_detail in (meta.get("executive_details", []) or []):
            if exec_detail.get("is_ai_relevant"):
                entities.append(ExtractedEntity(
                    entity_type="ai_executive",
                    text=f"{exec_detail.get('name', '')} - {exec_detail.get('title', '')}",
                    confidence=float(exec_detail.get("ai_score", 0.8)),
                    attributes={"title": exec_detail.get("title", "")},
                ))

    return entities


def _signal_to_evidence(signal: Dict[str, Any]) -> CS2Evidence:
    """
    Convert one ExternalSignal API response dict → CS2Evidence.
    Field names match app/models/signal.py ExternalSignal exactly.
    """
    meta     = signal.get("metadata") or {}
    resolved = _resolve_source(signal)

    # Fiscal year: metadata first, fall back to signal_date year
    fiscal_year: Optional[int] = meta.get("fiscal_year") or meta.get("year")
    if fiscal_year is None:
        sig_date_str = signal.get("signal_date", "")
        if sig_date_str:
            try:
                fiscal_year = datetime.fromisoformat(
                    sig_date_str.replace("Z", "+00:00")
                ).year
            except (ValueError, AttributeError):
                pass

    # extracted_at: created_at preferred, fall back to signal_date
    extracted_at_str = signal.get("created_at", signal.get("signal_date", ""))
    try:
        extracted_at = datetime.fromisoformat(
            extracted_at_str.replace("Z", "+00:00")
        )
    except (ValueError, AttributeError):
        extracted_at = datetime.utcnow()

    return CS2Evidence(
        evidence_id      = str(signal.get("id", "")),
        company_id       = str(signal.get("company_id", "")),
        source_type      = SourceType.from_signal_source(resolved),
        signal_category  = SignalCategory.from_signal_source(resolved),
        content          = _build_content(signal),
        extracted_at     = extracted_at,
        confidence       = float(signal.get("confidence", 0.8)),
        fiscal_year      = int(fiscal_year) if fiscal_year else None,
        source_url       = meta.get("verification_url") or meta.get("source_url"),
        raw_value        = signal.get("raw_value"),
        normalized_score = float(signal.get("normalized_score", 0)),
        extracted_entities = _extract_entities(resolved, meta),
    )


# ---------------------------------------------------------------------------
# CS2Client
# ---------------------------------------------------------------------------

class CS2Client:
    """
    CS2 Evidence Collection client.

    Fetches signals from your CS3 API, translates them into CS2Evidence
    objects, and deduplicates before returning.

    Usage:
        async with CS2Client() as client:
            # by UUID
            evidence = await client.get_evidence("0c5c7684-...")
            # by ticker
            evidence = await client.get_evidence_by_ticker("JPM")
    """

    def __init__(self, base_url: str = "http://localhost:8000"):
        """
        Args:
            base_url: Your CS3 FastAPI URL.
                      Local:  "http://localhost:8000"
                      Render: "https://pe-orgair-api.onrender.com"
        """
        self.base_url = base_url.rstrip("/")
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "CS2Client":
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=60.0,
            headers={"Accept": "application/json"},
        )
        return self

    async def __aexit__(self, *_) -> None:
        await self.close()

    @property
    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                timeout=60.0,
                headers={"Accept": "application/json"},
            )
        return self._client

    async def get_evidence(
        self,
        company_id: str,
        source_types: Optional[List[SourceType]] = None,
        signal_categories: Optional[List[SignalCategory]] = None,
        min_confidence: float = 0.0,
        page_size: int = 100,
    ) -> List[CS2Evidence]:
        """
        Fetch all evidence for a company.
        Hits: GET /api/v1/signals/companies/{company_id}
        Handles pagination and deduplication automatically.

        Args:
            company_id:        Company UUID string
            source_types:      Optional filter by CS4 SourceType
            signal_categories: Optional filter by SignalCategory
            min_confidence:    Drop items below this threshold (0-1)
            page_size:         Items per page, max 100
        """
        all_evidence: List[CS2Evidence] = []
        page = 1

        while True:
            try:
                resp = await self._http.get(
                    f"/api/v1/signals/companies/{company_id}",
                    params={"page": page, "page_size": page_size},
                )
                resp.raise_for_status()
            except httpx.HTTPStatusError as e:
                logger.error(
                    "cs2_fetch_error",
                    company_id=company_id,
                    status=e.response.status_code,
                    detail=e.response.text[:300],
                )
                raise
            except httpx.RequestError as e:
                logger.error("cs2_connection_error", company_id=company_id, error=str(e))
                raise

            data        = resp.json()
            items       = data.get("items", [])
            total_pages = data.get("total_pages", 1)

            if not items:
                break

            for raw in items:
                ev = _signal_to_evidence(raw)
                if ev.confidence < min_confidence:
                    continue
                if source_types and ev.source_type not in source_types:
                    continue
                if signal_categories and ev.signal_category not in signal_categories:
                    continue
                all_evidence.append(ev)

            if page >= total_pages:
                break
            page += 1

        # Deduplicate by (source_type + raw_value) fingerprint.
        # Confirmed necessary: JPM has 4 duplicate Glassdoor rows with
        # different UUIDs but identical content.
        seen_ids: set      = set()
        seen_content: set  = set()
        unique_evidence: List[CS2Evidence] = []

        for e in all_evidence:
            content_key = f"{e.source_type.value}::{e.raw_value}"
            if e.evidence_id in seen_ids or content_key in seen_content:
                continue
            seen_ids.add(e.evidence_id)
            seen_content.add(content_key)
            unique_evidence.append(e)

        if len(unique_evidence) < len(all_evidence):
            logger.warning(
                "cs2_duplicates_removed",
                company_id=company_id,
                original=len(all_evidence),
                unique=len(unique_evidence),
                removed=len(all_evidence) - len(unique_evidence),
            )

        logger.info(
            "cs2_evidence_fetched",
            company_id=company_id,
            total=len(unique_evidence),
            source_types=list({e.source_type.value for e in unique_evidence}),
        )
        return unique_evidence

    async def get_evidence_by_ticker(
        self,
        ticker: str,
        **kwargs,
    ) -> List[CS2Evidence]:
        """
        Look up company_id by ticker, then fetch evidence.
        Hits: GET /api/v1/companies?page_size=100
        """
        company_id = await self._resolve_ticker(ticker)
        return await self.get_evidence(company_id=company_id, **kwargs)

    async def get_signal_summary(self, company_id: str) -> Dict[str, Any]:
        """
        Fetch CompanySignalSummary.
        Hits: GET /api/v1/signals/companies/{company_id}/summary

        Returns dict with:
            technology_hiring_score, innovation_activity_score,
            digital_presence_score, leadership_signals_score,
            composite_score, signal_count, last_updated
        """
        resp = await self._http.get(
            f"/api/v1/signals/companies/{company_id}/summary"
        )
        resp.raise_for_status()
        return resp.json()

    async def mark_indexed(self, evidence_items: List[CS2Evidence]) -> int:
        """
        Mark evidence as indexed in CS4.
        Tracked locally — CS3 has no dedicated /mark-indexed endpoint.
        """
        count = 0
        for ev in evidence_items:
            ev.indexed_in_cs4 = True
            ev.indexed_at     = datetime.utcnow()
            count += 1
        logger.info("cs2_marked_indexed", count=count)
        return count

    async def _resolve_ticker(self, ticker: str) -> str:
        """
        Find company_id by ticker via GET /api/v1/companies.
        Your CompanyResponse has id (UUID) and ticker (str) fields.
        """
        resp = await self._http.get(
            "/api/v1/companies",
            params={"page_size": 100},
        )
        resp.raise_for_status()
        data  = resp.json()
        items = data.get("items", [])

        for company in items:
            if company.get("ticker", "").upper() == ticker.upper():
                return str(company["id"])

        raise ValueError(
            f"Ticker '{ticker}' not found. "
            f"Available: {[c.get('ticker') for c in items]}"
        )

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None