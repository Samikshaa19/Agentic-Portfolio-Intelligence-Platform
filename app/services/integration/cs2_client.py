"""
CS2 Evidence Collection client for CS4 RAG pipeline.

Verified against your exact enums in app/models/enums.py:

SignalSource values:
    linkedin, indeed, LinkedIn_Indeed, glassdoor, company_website,
    tech_stack_scrape, google_patents, sec_item_1_business,
    sec_item_1a_risk_factors, sec_item_7_mda, board_composition

SignalCategory values:
    technology_hiring, innovation_activity, digital_presence,
    leadership_signals, ai_governance, use_case_portfolio, culture

Dimension values (for reference, used in DimensionMapper):
    data_infrastructure, ai_governance, technology_stack,
    talent_skills, leadership_vision, use_case_portfolio, culture_change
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
# CS4-spec enums
# ---------------------------------------------------------------------------

class SourceType(str, Enum):
    """
    CS4 source type labels.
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
        Map your SignalSource.value → CS4 SourceType.
        Covers every value in app/models/enums.py SignalSource.
        """
        _map = {
            # --- app/models/enums.py SignalSource exact values ---
            "linkedin":                 cls.JOB_POSTING,        # SignalSource.LINKEDIN
            "indeed":                   cls.JOB_POSTING,        # SignalSource.INDEED
            "linkedin_indeed":          cls.JOB_POSTING,        # SignalSource.MULTIPLE
            "glassdoor":                cls.GLASSDOOR_REVIEW,   # SignalSource.GLASSDOOR
            "company_website":          cls.DIGITAL_PRESENCE,   # SignalSource.COMPANY_WEBSITE (overridden by _resolve_source for leadership)
            "tech_stack_scrape":        cls.DIGITAL_PRESENCE,   # SignalSource.TECH_STACK_SCRAPE
            "google_patents":           cls.PATENT_USPTO,       # SignalSource.GOOGLE_PATENTS
            "sec_item_1_business":      cls.SEC_10K_ITEM_1,     # SignalSource.SEC_ITEM_1_BUSINESS
            "sec_item_1a_risk_factors": cls.SEC_10K_ITEM_1A,    # SignalSource.SEC_ITEM_1A_RISK
            "sec_item_7_mda":           cls.SEC_10K_ITEM_7,     # SignalSource.SEC_ITEM_7_MDA
            "board_composition":        cls.BOARD_PROXY_DEF14A, # SignalSource.BOARD_COMPOSITION
            # --- app/models/enums.py SignalCategory values (used as fallback) ---
            "technology_hiring":        cls.JOB_POSTING,
            "innovation_activity":      cls.PATENT_USPTO,
            "digital_presence":         cls.DIGITAL_PRESENCE,
            "leadership_signals":       cls.LEADERSHIP,
            "ai_governance":            cls.AI_GOVERNANCE,
            "use_case_portfolio":       cls.USE_CASE_PORTFOLIO,
            "culture":                  cls.GLASSDOOR_REVIEW,   # SignalCategory.CULTURE
        }
        return _map.get(source_value.lower(), cls.UNKNOWN)


class SignalCategory(str, Enum):
    """
    CS4 signal categories.
    Maps from your SignalCategory enum (app/models/enums.py).
    """
    TECHNOLOGY_HIRING   = "technology_hiring"
    INNOVATION_ACTIVITY = "innovation_activity"
    DIGITAL_PRESENCE    = "digital_presence"
    LEADERSHIP_SIGNALS  = "leadership_signals"
    CULTURE_SIGNALS     = "culture_signals"
    GOVERNANCE_SIGNALS  = "governance_signals"

    @classmethod
    def from_signal_source(cls, source_value: str) -> "SignalCategory":
        """
        Derive CS4 SignalCategory from a source value string.
        Covers every SignalSource and SignalCategory value in app/models/enums.py.
        """
        _map = {
            # --- app/models/enums.py SignalSource exact values ---
            "linkedin":                 cls.TECHNOLOGY_HIRING,
            "indeed":                   cls.TECHNOLOGY_HIRING,
            "linkedin_indeed":          cls.TECHNOLOGY_HIRING,
            "glassdoor":                cls.CULTURE_SIGNALS,
            "company_website":          cls.DIGITAL_PRESENCE,   # overridden for leadership by _resolve_source
            "tech_stack_scrape":        cls.DIGITAL_PRESENCE,
            "google_patents":           cls.INNOVATION_ACTIVITY,
            "sec_item_1_business":      cls.DIGITAL_PRESENCE,
            "sec_item_1a_risk_factors": cls.GOVERNANCE_SIGNALS,
            "sec_item_7_mda":           cls.LEADERSHIP_SIGNALS,
            "board_composition":        cls.GOVERNANCE_SIGNALS,
            # --- app/models/enums.py SignalCategory exact values ---
            "technology_hiring":        cls.TECHNOLOGY_HIRING,
            "innovation_activity":      cls.INNOVATION_ACTIVITY,
            "digital_presence":         cls.DIGITAL_PRESENCE,
            "leadership_signals":       cls.LEADERSHIP_SIGNALS,
            "ai_governance":            cls.GOVERNANCE_SIGNALS,
            "use_case_portfolio":       cls.INNOVATION_ACTIVITY,
            "culture":                  cls.CULTURE_SIGNALS,    # SignalCategory.CULTURE
        }
        return _map.get(source_value.lower(), cls.DIGITAL_PRESENCE)


# ---------------------------------------------------------------------------
# CS2Evidence dataclass
# ---------------------------------------------------------------------------

@dataclass
class ExtractedEntity:
    """Structured entity pulled from signal metadata."""
    entity_type: str
    text: str
    confidence: float
    attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CS2Evidence:
    """
    Single evidence item in CS4-spec format.
    Built from your ExternalSignal (app/models/signal.py).
    """
    evidence_id: str
    company_id: str
    source_type: SourceType
    signal_category: SignalCategory
    content: str                        # paragraph for ChromaDB embedding
    extracted_at: datetime
    confidence: float                   # 0-1

    fiscal_year: Optional[int] = None
    source_url: Optional[str] = None
    page_number: Optional[int] = None
    raw_value: Optional[str] = None
    normalized_score: Optional[float] = None

    extracted_entities: List[ExtractedEntity] = field(default_factory=list)
    indexed_in_cs4: bool = False
    indexed_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Translation helpers
# ---------------------------------------------------------------------------

def _resolve_source(signal: Dict[str, Any]) -> str:
    """
    Pick the best source identifier from an ExternalSignal API dict.

    Special case: your leadership pipeline (LeadershipSignalCollector) stores
    signals with source='company_website' but category='leadership_signals'.
    When source='company_website' we defer to category to get the right mapping.

    For all other sources, source is more specific than category so we prefer it.
    Falls back to category if source doesn't resolve.
    """
    source_val   = signal.get("source", "unknown")
    category_val = signal.get("category", "unknown")

    # company_website is ambiguous — leadership pipeline uses it too
    if source_val.lower() == "company_website":
        return category_val

    # source resolves cleanly
    if SourceType.from_signal_source(source_val) != SourceType.UNKNOWN:
        return source_val

    # source unknown — fall back to category
    return category_val


def _build_content(signal: Dict[str, Any]) -> str:
    """
    Build a rich human-readable paragraph from an ExternalSignal dict.

    Metadata field names verified against your actual pipeline outputs:
      JobSignalCollector      -> total_jobs, ai_jobs, ai_job_ratio, skills_found
      PatentSignalCollector   -> ai_patents, recent_ai_patents, ai_categories, assignee
      SECItem1Analyzer        -> matched_keywords, use_case_score
      SECItem1AAnalyzer       -> matched_keywords, ai_risk_score
      SECItem7Analyzer        -> matched_keywords, ai_strategy_score
      LeadershipCollector     -> executives_found, ai_strategy_statements
      GlassdoorCollector      -> review_count, avg_rating,
                                 positive_keywords_found, negative_keywords_found
      BoardAnalyzer           -> total_board_members, ai_board_members, matched_keywords
      TechSignalCollector     -> technologies_found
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

    if source_type == SourceType.JOB_POSTING:
        total   = meta.get("total_jobs", meta.get("total_postings", ""))
        ai_jobs = meta.get("ai_jobs", meta.get("ai_job_count", ""))
        ratio   = meta.get("ai_job_ratio", meta.get("ai_ratio", ""))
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

    elif source_type == SourceType.PATENT_USPTO:
        assignee   = meta.get("assignee", "")
        ai_patents = meta.get("ai_patents", meta.get("ai_patents_count", ""))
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

    elif source_type in (
        SourceType.SEC_10K_ITEM_1,
        SourceType.SEC_10K_ITEM_1A,
        SourceType.SEC_10K_ITEM_7,
    ):
        # actual key is keywords_matched (dict), not matched_keywords (list)
        keywords_matched = meta.get("keywords_matched", {})
        all_keywords = [kw for kws in keywords_matched.values() for kw in kws]
        total_found = meta.get("total_keywords_found", "")
        section = meta.get("section", "")
        if section:
            lines.append(f"Section: {section}.")
        if all_keywords:
            lines.append(f"AI keywords matched: {', '.join(str(k) for k in all_keywords[:15])}.")
        if total_found:
            lines.append(f"Total keywords found: {total_found}.")

    elif source_type == SourceType.LEADERSHIP:
        executives = meta.get("executives_found", meta.get("executive_count", ""))
        ai_execs   = meta.get("ai_background_executives", "")
        strategy   = meta.get("ai_strategy_statements", [])
        if executives:
            lines.append(f"Executives profiled: {executives}.")
        if ai_execs:
            lines.append(f"Executives with AI background: {ai_execs}.")
        if strategy:
            lines.append(f"AI strategy statements found: {len(strategy)}.")

    elif source_type == SourceType.GLASSDOOR_REVIEW:
        reviews = meta.get("review_count", "")
        rating  = meta.get("avg_rating", "")
        pos_kw  = meta.get("positive_keywords_found", meta.get("positive_keywords", []))
        neg_kw  = meta.get("negative_keywords_found", meta.get("negative_keywords", []))
        if reviews:
            lines.append(f"Employee reviews analyzed: {reviews}.")
        if rating:
            lines.append(f"Average rating: {rating}.")
        if pos_kw:
            lines.append(f"Positive culture signals: {', '.join(str(k) for k in pos_kw[:8])}.")
        if neg_kw:
            lines.append(f"Negative culture signals: {', '.join(str(k) for k in neg_kw[:5])}.")

    elif source_type == SourceType.BOARD_PROXY_DEF14A:
        total_mem  = meta.get("total_board_members", "")
        ai_members = meta.get("ai_board_members", meta.get("tech_board_members", ""))
        keywords   = meta.get("matched_keywords", [])
        if total_mem:
            lines.append(f"Board members analyzed: {total_mem}.")
        if ai_members:
            lines.append(f"Board members with AI/tech background: {ai_members}.")
        if keywords:
            lines.append(f"Governance keywords matched: {', '.join(str(k) for k in keywords[:10])}.")

    elif source_type == SourceType.DIGITAL_PRESENCE:
        techs = meta.get("technologies_found", meta.get("tech_stack", []))
        if techs:
            lines.append(f"Technologies detected: {', '.join(str(t) for t in techs[:10])}.")

    lines.append(f"Signal score: {score:.1f}/100.")
    return " ".join(lines)


def _extract_entities(resolved_source: str, meta: Dict[str, Any]) -> List[ExtractedEntity]:
    """
    Pull structured entities from signal metadata.
    Field names verified against actual metadata output from debug run.
    """
    entities: List[ExtractedEntity] = []
    source_type = SourceType.from_signal_source(resolved_source)

    # --- Score components (present in most signals) ---
    for component, val in (
        meta.get("component_scores", meta.get("score_breakdown", {})) or {}
    ).items():
        entities.append(ExtractedEntity(
            entity_type="score_component",
            text=component,
            confidence=1.0,
            attributes={"value": float(val) if val is not None else 0.0},
        ))

    # --- Job posting (LinkedIn_Indeed) ---
    # actual keys: skills_found, top_skills, ai_jobs, total_jobs, ai_ratio
    if source_type == SourceType.JOB_POSTING:
        for skill in meta.get("skills_found", []):
            entities.append(ExtractedEntity(
                entity_type="ai_skill", text=str(skill), confidence=0.9
            ))

    # --- SEC signals (Item 1, 1A, 7) ---
    # actual key: keywords_matched (dict of category -> [kw list])
    # NOT matched_keywords — that was wrong
    elif source_type in (
        SourceType.SEC_10K_ITEM_1,
        SourceType.SEC_10K_ITEM_1A,
        SourceType.SEC_10K_ITEM_7,
    ):
        keywords_matched = meta.get("keywords_matched", {})
        for category, kw_list in keywords_matched.items():
            for kw in kw_list:
                entities.append(ExtractedEntity(
                    entity_type="sec_keyword",
                    text=str(kw),
                    confidence=0.9,
                    attributes={"category": category},
                ))

    # --- Patent (google_patents) ---
    # actual keys: ai_categories, ai_patent_count, keyword_matches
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

    # --- Glassdoor ---
    # actual keys: positive_keywords, negative_keywords (NOT _found suffix)
    elif source_type == SourceType.GLASSDOOR_REVIEW:
        for kw in meta.get("positive_keywords", meta.get("positive_keywords_found", [])):
            entities.append(ExtractedEntity(
                entity_type="culture_positive", text=str(kw), confidence=0.8
            ))
        for kw in meta.get("negative_keywords", meta.get("negative_keywords_found", [])):
            entities.append(ExtractedEntity(
                entity_type="culture_negative", text=str(kw), confidence=0.8
            ))

    # --- Board proxy (board_composition) ---
    # actual keys: board_member_details, ai_experts, score_breakdown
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

    # --- Tech stack (tech_stack_scrape) ---
    # actual key: ai_technologies (list of dicts with name, category, confidence)
    elif source_type == SourceType.DIGITAL_PRESENCE:
        for tech in (meta.get("ai_technologies", []) or []):
            entities.append(ExtractedEntity(
                entity_type="ai_technology",
                text=tech.get("name", str(tech)),
                confidence=float(tech.get("confidence", 0.8)),
                attributes={"category": tech.get("category", "")},
            ))

    # --- Leadership (company_website + category=leadership_signals) ---
    # actual keys: executive_details (list), ai_executives (count)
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
    Field names verified against app/models/signal.py ExternalSignal
    and get_signals_for_company() in app/services/signal_service.py.
    """
    meta     = signal.get("metadata") or {}
    resolved = _resolve_source(signal)

    # Fiscal year: explicit metadata field first, fall back to signal_date year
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

    # extracted_at: created_at preferred (storage time), fall back to signal_date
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
    Fetches signals from your CS3 API and returns deduplicated CS2Evidence
    objects ready for ChromaDB indexing.

    Usage:
        async with CS2Client() as client:
            evidence = await client.get_evidence("0c5c7684-...")
            evidence = await client.get_evidence_by_ticker("JPM")
    """

    def __init__(self, base_url: str = "http://localhost:8000"):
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
        Fetch all evidence for a company from GET /api/v1/signals/companies/{company_id}.
        Handles pagination and deduplication automatically.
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
                    "cs2_fetch_http_error",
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

        # Deduplicate — your Snowflake table can have duplicate signals if
        # collection pipelines ran multiple times (confirmed: 4x Glassdoor for JPM).
        # Dedup by (source_type + raw_value) fingerprint since duplicate rows
        # have different UUIDs but identical content.
        seen_ids: set = set()
        seen_content: set = set()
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
        """Look up company_id by ticker then fetch evidence."""
        company_id = await self._resolve_ticker(ticker)
        return await self.get_evidence(company_id=company_id, **kwargs)

    async def get_signal_summary(self, company_id: str) -> Dict[str, Any]:
        """
        Fetch CompanySignalSummary from GET /api/v1/signals/companies/{company_id}/summary.
        Returns: technology_hiring_score, innovation_activity_score,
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
        CS3 has no dedicated /mark-indexed endpoint so we track locally.
        """
        count = 0
        for ev in evidence_items:
            ev.indexed_in_cs4 = True
            ev.indexed_at = datetime.utcnow()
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