"""
CS2 Evidence Collection client for CS4 RAG pipeline.

Wraps your existing CS3 signals endpoints and translates your ExternalSignal
model into the CS4-spec CS2Evidence format that the vector store and
hybrid retriever expect.

Your CS3 endpoints used:
  GET /api/v1/signals/companies/{company_id}          -> paginated ExternalSignal list
  GET /api/v1/signals/companies/{company_id}/summary  -> CompanySignalSummary
  POST /api/v1/signals/companies/{company_id}/summary/refresh -> trigger re-index

Your SignalSource enum values (from app/scoring/evidence_mapper.py):
  technology_hiring, innovation_activity, digital_presence, leadership_signals,
  sec_item_1_business, sec_item_1a_risk_factors, sec_item_7_mda,
  glassdoor_reviews, board_composition, ai_governance, use_case_portfolio
"""

from __future__ import annotations

import httpx
import structlog
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID

logger = structlog.get_logger()


# ---------------------------------------------------------------------------
# CS2-spec enums — translated from your SignalSource / SignalCategory values
# ---------------------------------------------------------------------------

class SourceType(str, Enum):
    """
    CS4 source type labels.
    Maps from your SignalSource enum (app/scoring/evidence_mapper.py).
    """
    SEC_10K_ITEM_1    = "sec_10k_item_1"       # sec_item_1_business
    SEC_10K_ITEM_1A   = "sec_10k_item_1a"      # sec_item_1a_risk_factors
    SEC_10K_ITEM_7    = "sec_10k_item_7"        # sec_item_7_mda
    JOB_POSTING       = "job_posting"           # technology_hiring
    PATENT_USPTO      = "patent_uspto"          # innovation_activity
    GLASSDOOR_REVIEW  = "glassdoor_review"      # glassdoor_reviews
    BOARD_PROXY_DEF14A = "board_proxy_def14a"   # board_composition
    LEADERSHIP        = "leadership_signals"    # leadership_signals
    DIGITAL_PRESENCE  = "digital_presence"      # digital_presence
    AI_GOVERNANCE     = "ai_governance"         # ai_governance
    USE_CASE_PORTFOLIO = "use_case_portfolio"   # use_case_portfolio
    UNKNOWN           = "unknown"

    @classmethod
    def from_signal_source(cls, source_value: str) -> "SourceType":
        """
        Convert your SignalSource.value string to CS4 SourceType.
        Handles all values in your SignalSource enum.
        """
        _map = {
            "technology_hiring":        cls.JOB_POSTING,
            "innovation_activity":      cls.PATENT_USPTO,
            "digital_presence":         cls.DIGITAL_PRESENCE,
            "leadership_signals":       cls.LEADERSHIP,
            "sec_item_1_business":      cls.SEC_10K_ITEM_1,
            "sec_item_1a_risk_factors": cls.SEC_10K_ITEM_1A,
            "sec_item_7_mda":           cls.SEC_10K_ITEM_7,
            "glassdoor_reviews":        cls.GLASSDOOR_REVIEW,
            "board_composition":        cls.BOARD_PROXY_DEF14A,
            "ai_governance":            cls.AI_GOVERNANCE,
            "use_case_portfolio":       cls.USE_CASE_PORTFOLIO,
        }
        return _map.get(source_value.lower(), cls.UNKNOWN)


class SignalCategory(str, Enum):
    """
    CS4 signal categories — maps from your SignalCategory (app/models/enums.py).
    Used by the DimensionMapper in CS4 to route evidence to the right dimensions.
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
        Derive a CS4 SignalCategory from a SignalSource value.
        Your ExternalSignal has both .category and .source — we use source
        because it carries more specificity (e.g. sec_item_1a -> governance).
        """
        _map = {
            "technology_hiring":        cls.TECHNOLOGY_HIRING,
            "innovation_activity":      cls.INNOVATION_ACTIVITY,
            "digital_presence":         cls.DIGITAL_PRESENCE,
            "leadership_signals":       cls.LEADERSHIP_SIGNALS,
            "sec_item_1_business":      cls.DIGITAL_PRESENCE,       # Item 1 = business desc
            "sec_item_1a_risk_factors": cls.GOVERNANCE_SIGNALS,     # Item 1A = risk/governance
            "sec_item_7_mda":           cls.LEADERSHIP_SIGNALS,     # MD&A = leadership vision
            "glassdoor_reviews":        cls.CULTURE_SIGNALS,
            "board_composition":        cls.GOVERNANCE_SIGNALS,
            "ai_governance":            cls.GOVERNANCE_SIGNALS,
            "use_case_portfolio":       cls.INNOVATION_ACTIVITY,
        }
        return _map.get(source_value.lower(), cls.DIGITAL_PRESENCE)


# ---------------------------------------------------------------------------
# CS2Evidence dataclass — the canonical evidence item CS4 RAG consumes
# ---------------------------------------------------------------------------

@dataclass
class ExtractedEntity:
    """
    Structured entity pulled from evidence text.
    Populated from your signal metadata fields (e.g. ai_keywords_used,
    matched_keywords, component_scores, etc.)
    """
    entity_type: str          # "ai_technology", "skill", "score_component", etc.
    text: str                 # the actual value / keyword
    confidence: float         # 0–1
    attributes: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CS2Evidence:
    """
    Single evidence item in CS4-spec format.

    Built from your ExternalSignal (app/models/signal.py):
      evidence_id      <- signal.id
      company_id       <- signal.company_id
      source_type      <- SourceType.from_signal_source(signal.source.value)
      signal_category  <- SignalCategory.from_signal_source(signal.source.value)
      content          <- _build_content(signal)   ← human-readable text for embedding
      confidence       <- signal.confidence
      extracted_entities <- _extract_entities(signal.metadata)
      fiscal_year      <- signal.metadata.get("fiscal_year")
      source_url       <- signal.metadata.get("verification_url") or source_url
    """
    evidence_id: str
    company_id: str
    source_type: SourceType
    signal_category: SignalCategory
    content: str                        # The text that will be embedded in ChromaDB
    extracted_at: datetime
    confidence: float                   # 0–1

    fiscal_year: Optional[int] = None
    source_url: Optional[str] = None
    page_number: Optional[int] = None
    raw_value: Optional[str] = None     # Original observation e.g. "31/79 AI jobs"
    normalized_score: Optional[float] = None  # 0–100, useful for filtering

    extracted_entities: List[ExtractedEntity] = field(default_factory=list)
    indexed_in_cs4: bool = False
    indexed_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Translation helpers
# ---------------------------------------------------------------------------

def _build_content(signal: Dict[str, Any]) -> str:
    """
    Build a rich text string from an ExternalSignal dict for embedding.

    Your signals don't have free-text 'content' fields — instead the
    evidence lives in raw_value + metadata.  We construct a descriptive
    paragraph so the sentence encoder gets meaningful text.

    Examples produced:
      "Job Posting Signal for NVDA: 31/79 AI jobs found.
       Skills: pytorch, tensorflow, mlops. AI job ratio: 0.39."

      "Patent Signal for JPM: 42 AI patents found (8 in last year).
       Categories: machine_learning, nlp. Score: 72/100."
    """
    source_val  = signal.get("source", "unknown")
    raw_value   = signal.get("raw_value", "")
    score       = signal.get("normalized_score", 0)
    meta        = signal.get("metadata") or {}
    company_id  = signal.get("company_id", "")

    source_type = SourceType.from_signal_source(source_val)

    lines = [f"[{source_type.value.upper()}] Evidence for company {company_id}."]

    if raw_value:
        lines.append(f"Observation: {raw_value}.")

    # --- Source-specific enrichment from metadata ---
    if source_type == SourceType.JOB_POSTING:
        total = meta.get("total_jobs", meta.get("total_postings", ""))
        ai_jobs = meta.get("ai_jobs", meta.get("ai_job_count", ""))
        ratio = meta.get("ai_job_ratio", meta.get("ai_ratio", ""))
        skills = meta.get("skills_found", meta.get("top_skills", []))
        if total:
            lines.append(f"Total job postings analyzed: {total}.")
        if ai_jobs:
            lines.append(f"AI/ML job postings: {ai_jobs}.")
        if ratio:
            lines.append(f"AI job ratio: {ratio:.2%}." if isinstance(ratio, float) else f"AI job ratio: {ratio}.")
        if skills:
            lines.append(f"Skills identified: {', '.join(skills[:10])}.")

    elif source_type == SourceType.PATENT_USPTO:
        ai_patents = meta.get("ai_patents", meta.get("ai_patents_count", ""))
        recent = meta.get("recent_ai_patents", "")
        categories = meta.get("ai_categories", [])
        assignee = meta.get("assignee", "")
        if assignee:
            lines.append(f"Patent assignee: {assignee}.")
        if ai_patents:
            lines.append(f"AI-related patents filed: {ai_patents}.")
        if recent:
            lines.append(f"Recent AI patents (last year): {recent}.")
        if categories:
            lines.append(f"AI patent categories: {', '.join(categories)}.")

    elif source_type in (SourceType.SEC_10K_ITEM_1, SourceType.SEC_10K_ITEM_1A, SourceType.SEC_10K_ITEM_7):
        use_cases = meta.get("use_case_score", meta.get("use_cases_found", ""))
        keywords  = meta.get("matched_keywords", meta.get("ai_keywords_found", []))
        sections  = meta.get("sections_analyzed", "")
        if sections:
            lines.append(f"SEC sections analyzed: {sections}.")
        if keywords:
            lines.append(f"AI keywords matched: {', '.join(keywords[:15])}.")
        if use_cases:
            lines.append(f"Use case references: {use_cases}.")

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
        reviews    = meta.get("review_count", "")
        rating     = meta.get("avg_rating", "")
        pos_kw     = meta.get("positive_keywords", [])
        neg_kw     = meta.get("negative_keywords", [])
        if reviews:
            lines.append(f"Employee reviews analyzed: {reviews}.")
        if rating:
            lines.append(f"Average rating: {rating}.")
        if pos_kw:
            lines.append(f"Positive culture signals: {', '.join(pos_kw[:8])}.")
        if neg_kw:
            lines.append(f"Negative culture signals: {', '.join(neg_kw[:5])}.")

    elif source_type == SourceType.BOARD_PROXY_DEF14A:
        ai_members = meta.get("ai_board_members", meta.get("tech_board_members", ""))
        total_mem  = meta.get("total_board_members", "")
        keywords   = meta.get("matched_keywords", [])
        if total_mem:
            lines.append(f"Board members analyzed: {total_mem}.")
        if ai_members:
            lines.append(f"Board members with AI/tech background: {ai_members}.")
        if keywords:
            lines.append(f"Governance keywords matched: {', '.join(keywords[:10])}.")

    lines.append(f"Signal score: {score:.1f}/100.")
    return " ".join(lines)


def _extract_entities(source_val: str, meta: Dict[str, Any]) -> List[ExtractedEntity]:
    """
    Pull structured entities out of your signal metadata.
    Gives the RAG pipeline queryable facts beyond raw text.
    """
    entities: List[ExtractedEntity] = []
    source_type = SourceType.from_signal_source(source_val)

    # Keywords / skills are always useful entities
    for kw in meta.get("skills_found", meta.get("matched_keywords", meta.get("ai_keywords_used", []))):
        entities.append(ExtractedEntity(
            entity_type="ai_keyword",
            text=str(kw),
            confidence=0.9,
        ))

    # Score components → entities so scorer can query "what drove this score?"
    for component, val in (meta.get("component_scores", meta.get("score_breakdown", {})) or {}).items():
        entities.append(ExtractedEntity(
            entity_type="score_component",
            text=component,
            confidence=1.0,
            attributes={"value": float(val) if val else 0.0},
        ))

    # Source-specific high-value entities
    if source_type == SourceType.PATENT_USPTO:
        for cat in meta.get("ai_categories", []):
            entities.append(ExtractedEntity(entity_type="patent_category", text=cat, confidence=0.95))

    if source_type == SourceType.LEADERSHIP:
        for stmt in (meta.get("ai_strategy_statements") or [])[:5]:
            entities.append(ExtractedEntity(entity_type="strategy_statement", text=str(stmt)[:200], confidence=0.85))

    if source_type == SourceType.GLASSDOOR_REVIEW:
        for kw in meta.get("positive_keywords", []):
            entities.append(ExtractedEntity(entity_type="culture_positive", text=kw, confidence=0.8))
        for kw in meta.get("negative_keywords", []):
            entities.append(ExtractedEntity(entity_type="culture_negative", text=kw, confidence=0.8))

    return entities


def _signal_to_evidence(raw: Dict[str, Any]) -> CS2Evidence:
    """
    Convert one ExternalSignal API response dict → CS2Evidence.
    This is the core translation layer.
    """
    source_val = raw.get("source", raw.get("category", "unknown"))
    meta       = raw.get("metadata") or {}

    # Try to parse fiscal year from metadata or signal_date
    fiscal_year: Optional[int] = meta.get("fiscal_year") or meta.get("year")
    if fiscal_year is None:
        sig_date_str = raw.get("signal_date", "")
        if sig_date_str:
            try:
                fiscal_year = datetime.fromisoformat(sig_date_str.replace("Z", "+00:00")).year
            except (ValueError, AttributeError):
                pass

    extracted_at_str = raw.get("created_at", raw.get("signal_date", ""))
    try:
        extracted_at = datetime.fromisoformat(extracted_at_str.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        extracted_at = datetime.utcnow()

    return CS2Evidence(
        evidence_id      = str(raw.get("id", "")),
        company_id       = str(raw.get("company_id", "")),
        source_type      = SourceType.from_signal_source(source_val),
        signal_category  = SignalCategory.from_signal_source(source_val),
        content          = _build_content(raw),
        extracted_at     = extracted_at,
        confidence       = float(raw.get("confidence", 0.8)),
        fiscal_year      = int(fiscal_year) if fiscal_year else None,
        source_url       = meta.get("verification_url") or meta.get("source_url"),
        raw_value        = raw.get("raw_value"),
        normalized_score = float(raw.get("normalized_score", 0)),
        extracted_entities = _extract_entities(source_val, meta),
    )


# ---------------------------------------------------------------------------
# CS2Client — the public API surface CS4 uses
# ---------------------------------------------------------------------------

class CS2Client:
    """
    CS2 Evidence Collection client.

    Fetches evidence from your existing CS3 signals endpoints and
    returns CS2Evidence objects ready for ChromaDB indexing.

    Usage:
        async with CS2Client() as client:
            evidence = await client.get_evidence("JPM")
            print(f"{len(evidence)} evidence items for JPM")
    """

    def __init__(self, base_url: str = "http://localhost:8000"):
        """
        Args:
            base_url: Your CS3 FastAPI base URL.
                      Defaults to localhost:8000 (local dev).
                      For Render: "https://pe-orgair-api.onrender.com"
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

    # ------------------------------------------------------------------
    # Core: fetch evidence for a company
    # ------------------------------------------------------------------

    async def get_evidence(
        self,
        company_id: str,
        source_types: Optional[List[SourceType]] = None,
        signal_categories: Optional[List[SignalCategory]] = None,
        min_confidence: float = 0.0,
        page_size: int = 100,
    ) -> List[CS2Evidence]:
        """
        Fetch all evidence for a company from your signals endpoint.

        Hits: GET /api/v1/signals/companies/{company_id}?page_size=N

        Args:
            company_id:       Company UUID (from your COMPANIES table)
            source_types:     Optional filter — only return these source types
            signal_categories: Optional filter — only return these categories
            min_confidence:   Drop evidence below this confidence threshold (0–1)
            page_size:        How many signals to fetch per page (max 100)

        Returns:
            List of CS2Evidence ready for ChromaDB indexing
        """
        all_evidence: List[CS2Evidence] = []
        page = 1

        while True:
            params: Dict[str, Any] = {"page": page, "page_size": page_size}

            try:
                resp = await self._http.get(
                    f"/api/v1/signals/companies/{company_id}",
                    params=params,
                )
                resp.raise_for_status()
            except httpx.HTTPStatusError as e:
                logger.error(
                    "cs2_fetch_error",
                    company_id=company_id,
                    status=e.response.status_code,
                    detail=e.response.text[:200],
                )
                raise
            except httpx.RequestError as e:
                logger.error("cs2_connection_error", company_id=company_id, error=str(e))
                raise

            data = resp.json()

            # Handle both paginated {"items": [...]} and bare list responses
            if isinstance(data, dict):
                items = data.get("items", [])
                total_pages = data.get("total_pages", 1)
            else:
                items = data
                total_pages = 1

            if not items:
                break

            for raw in items:
                ev = _signal_to_evidence(raw)

                # Apply confidence filter
                if ev.confidence < min_confidence:
                    continue

                # Apply source_type filter
                if source_types and ev.source_type not in source_types:
                    continue

                # Apply signal_category filter
                if signal_categories and ev.signal_category not in signal_categories:
                    continue

                all_evidence.append(ev)

            if page >= total_pages:
                break
            page += 1

        logger.info(
            "cs2_evidence_fetched",
            company_id=company_id,
            total=len(all_evidence),
            source_types=list({e.source_type.value for e in all_evidence}),
        )
        return all_evidence

    async def get_evidence_by_ticker(
        self,
        ticker: str,
        company_lookup_url: str = "/api/v1/companies",
        **kwargs,
    ) -> List[CS2Evidence]:
        """
        Convenience method: look up company_id by ticker, then fetch evidence.

        Args:
            ticker: e.g. "JPM", "NVDA"
            **kwargs: forwarded to get_evidence()
        """
        company_id = await self._resolve_ticker(ticker, company_lookup_url)
        return await self.get_evidence(company_id=company_id, **kwargs)

    # ------------------------------------------------------------------
    # Summary: quick stats without fetching all evidence
    # ------------------------------------------------------------------

    async def get_signal_summary(self, company_id: str) -> Dict[str, Any]:
        """
        Fetch the CompanySignalSummary for a company.
        Hits: GET /api/v1/signals/companies/{company_id}/summary

        Returns the raw dict with keys:
          technology_hiring_score, innovation_activity_score,
          digital_presence_score, leadership_signals_score,
          composite_score, signal_count, last_updated
        """
        resp = await self._http.get(f"/api/v1/signals/companies/{company_id}/summary")
        resp.raise_for_status()
        return resp.json()

    # ------------------------------------------------------------------
    # Mark indexed: tell CS3 which evidence has been indexed in CS4
    # ------------------------------------------------------------------

    async def mark_indexed(self, evidence_items: List[CS2Evidence]) -> int:
        """
        Mark evidence as indexed in CS4 by triggering a summary refresh.

        Your CS3 doesn't have a dedicated /mark-indexed endpoint, so we
        trigger the summary/refresh which updates last_updated — a lightweight
        way to record that indexing happened.

        Returns count of items marked.
        """
        # Group by company_id for efficiency
        by_company: Dict[str, List[CS2Evidence]] = {}
        for ev in evidence_items:
            by_company.setdefault(ev.company_id, []).append(ev)

        marked = 0
        for cid, items in by_company.items():
            try:
                resp = await self._http.post(
                    f"/api/v1/signals/companies/{cid}/summary/refresh"
                )
                resp.raise_for_status()
                marked += len(items)
                logger.info("cs2_marked_indexed", company_id=cid, count=len(items))
            except httpx.HTTPStatusError as e:
                logger.warning(
                    "cs2_mark_indexed_failed",
                    company_id=cid,
                    status=e.response.status_code,
                )

        return marked

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _resolve_ticker(self, ticker: str, companies_url: str) -> str:
        """Look up a company_id by ticker symbol."""
        resp = await self._http.get(companies_url, params={"page_size": 100})
        resp.raise_for_status()
        data = resp.json()
        items = data.get("items", data) if isinstance(data, dict) else data
        for c in items:
            if c.get("ticker", "").upper() == ticker.upper():
                return str(c["id"])
        raise ValueError(f"Company with ticker '{ticker}' not found.")

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None