"""
CS4 Task 7.0a: CS1 Company Service Integration
================================================
File: app/services/integration/cs1_company_service.py

Single file — HTTP client + business logic merged.
No external dependencies beyond httpx and structlog.
Does NOT import anything from app.services.* so it never
triggers redis_cache, snowflake, or settings.

Provides:
  1. Portfolio filtering  — get all companies from CS1, filter by sector
  2. Sector lookup        — get sector string for PositionFactor calculation
  3. Market cap percentile — config-driven, CS1 has no market cap data
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
import httpx
import structlog

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_BASE_URL   = "http://localhost:8000/api/v1"
DEFAULT_TIMEOUT    = 120.0  # Increased from 30s to 120s
MAX_RETRIES        = 3
RETRY_BACKOFF_BASE = 0.5

INDUSTRY_CACHE_TTL = 3600   # 1 hour  — industries rarely change
COMPANY_CACHE_TTL  = 300    # 5 mins  — companies change more often

# ---------------------------------------------------------------------------
# Fallback weights
# Used when /dimension-weights endpoint is unreachable.
# Mirrors VRCalculator.SECTOR_WEIGHTS exactly.
# Includes "industrials" as a separate entry (stored as its own sector in CS1)
# ---------------------------------------------------------------------------

FALLBACK_SECTOR_WEIGHTS: Dict[str, Dict[str, float]] = {
    "technology": {
        "data_infrastructure": 0.25, "ai_governance": 0.15,
        "technology_stack": 0.20,    "talent": 0.20,
        "leadership": 0.10,          "use_case_portfolio": 0.05, "culture": 0.05,
    },
    "financial": {
        "data_infrastructure": 0.25, "ai_governance": 0.25,
        "technology_stack": 0.15,    "talent": 0.15,
        "leadership": 0.10,          "use_case_portfolio": 0.05, "culture": 0.05,
    },
    "healthcare": {
        "data_infrastructure": 0.25, "ai_governance": 0.25,
        "technology_stack": 0.15,    "talent": 0.15,
        "leadership": 0.10,          "use_case_portfolio": 0.05, "culture": 0.05,
    },
    "retail": {
        "data_infrastructure": 0.25, "ai_governance": 0.15,
        "technology_stack": 0.15,    "talent": 0.15,
        "leadership": 0.10,          "use_case_portfolio": 0.15, "culture": 0.05,
    },
    "manufacturing": {
        "data_infrastructure": 0.25, "ai_governance": 0.20,
        "technology_stack": 0.15,    "talent": 0.15,
        "leadership": 0.10,          "use_case_portfolio": 0.10, "culture": 0.05,
    },
    "industrials": {
        "data_infrastructure": 0.25, "ai_governance": 0.20,
        "technology_stack": 0.15,    "talent": 0.15,
        "leadership": 0.10,          "use_case_portfolio": 0.10, "culture": 0.05,
    },
    "services": {
        "data_infrastructure": 0.25, "ai_governance": 0.20,
        "technology_stack": 0.15,    "talent": 0.15,
        "leadership": 0.10,          "use_case_portfolio": 0.10, "culture": 0.05,
    },
}

# ---------------------------------------------------------------------------
# Market cap percentile
# The ONE value that cannot come from the CS1 API — it has no market cap data.
# Injected at construction time so callers can override without code changes.
# ---------------------------------------------------------------------------

DEFAULT_MARKET_CAP_PERCENTILES: Dict[str, float] = {
    "technology":    0.99,
    "financial":     0.80,
    "healthcare":    0.70,
    "retail":        0.60,
    "consumer":      0.60,
    "manufacturing": 0.40,
    "industrials":   0.40,
    "services":      0.30,
}

# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class CS1ClientError(Exception):
    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"CS1 API error {status_code}: {detail}")

class CS1ConnectionError(Exception):
    pass

class CS1TimeoutError(Exception):
    pass

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class IndustryRecord:
    """Live data from GET /industries."""
    id: str
    name: str
    sector: str       # normalised lowercase
    h_r_base: float


@dataclass
class CompanyContext:
    """
    Everything CS4 needs about a company before scoring.
    Consumed by LiteLLM router, RAG retriever, PositionFactorCalculator.
    """
    company_id: str
    name: str
    ticker: str
    industry_id: str
    industry_name: str
    sector: str                         # normalised lowercase, from industries table
    h_r_base: float                     # from industries table — used by HRCalculator
    position_factor: float              # from companies table
    market_cap_percentile: float        # from injected config
    dimension_weights: Dict[str, float] = field(default_factory=dict)


@dataclass
class PortfolioSummary:
    """All companies returned by CS1, grouped by sector."""
    companies: List[CompanyContext]
    by_sector: Dict[str, List[CompanyContext]] = field(default_factory=dict)
    total: int = 0
    sectors_found: List[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Simple in-process TTL cache
# ---------------------------------------------------------------------------

@dataclass
class _CacheEntry:
    value: object
    expires_at: float


class _TTLCache:
    def __init__(self):
        self._store: Dict[str, _CacheEntry] = {}

    def get(self, key: str) -> Optional[object]:
        entry = self._store.get(key)
        if entry and time.monotonic() < entry.expires_at:
            return entry.value
        return None

    def set(self, key: str, value: object, ttl: float) -> None:
        self._store[key] = _CacheEntry(
            value=value,
            expires_at=time.monotonic() + ttl
        )

    def invalidate(self, key: str) -> None:
        self._store.pop(key, None)

    def clear(self) -> None:
        self._store.clear()


# ---------------------------------------------------------------------------
# CS1 Company Service  (HTTP client + business logic in one place)
# ---------------------------------------------------------------------------

class CS1CompanyService:
    """
    CS4 Task 7.0a — CS1 Company Service.

    Connects to the CS1 FastAPI platform and provides:
      1. Company metadata for portfolio filtering
      2. Sector lookup for PositionFactor calculation
      3. Market cap percentile for peer comparison

    Usage:
        async with CS1CompanyService() as svc:
            ctx     = await svc.get_company_context("CAT")
            summary = await svc.get_all_companies()
            sector  = await svc.get_sector("JPM")
            pct     = svc.get_market_cap_percentile("financial")
    """

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        market_cap_percentiles: Optional[Dict[str, float]] = None,
    ):
        self._base_url = base_url.rstrip("/")
        self._mcap     = market_cap_percentiles or DEFAULT_MARKET_CAP_PERCENTILES
        self._cache    = _TTLCache()
        self._http: Optional[httpx.AsyncClient] = None
        self._weights_cache: Optional[Dict[str, Dict[str, float]]] = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def __aenter__(self) -> "CS1CompanyService":
        self._http = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=DEFAULT_TIMEOUT,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._http:
            await self._http.aclose()
            self._http = None

    # ------------------------------------------------------------------
    # 1. Portfolio filtering
    # ------------------------------------------------------------------

    async def get_all_companies(
        self,
        sector_filter: Optional[str] = None,
    ) -> PortfolioSummary:
        """
        Fetch ALL companies from CS1 — no hardcoded ticker list.
        Optionally filter by sector.
        """
        cache_key = f"companies:{sector_filter or 'all'}"
        cached = self._cache.get(cache_key)
        if cached:
            return cached

        industry_map, weights = await asyncio.gather(
            self._get_industry_map(),
            self._get_weights(),
        )

        page, all_items = 1, []
        while True:
            result = await self._get(
                "/companies", params={"page": page, "page_size": 100}
            )
            all_items.extend(result.get("items", []))
            if page >= result.get("total_pages", 1):
                break
            page += 1

        contexts: List[CompanyContext] = []
        for item in all_items:
            ctx = self._build_context(item, industry_map, weights)
            if sector_filter and ctx.sector != _normalise(sector_filter):
                continue
            contexts.append(ctx)

        by_sector: Dict[str, List[CompanyContext]] = {}
        for ctx in contexts:
            by_sector.setdefault(ctx.sector, []).append(ctx)

        summary = PortfolioSummary(
            companies=contexts,
            by_sector=by_sector,
            total=len(contexts),
            sectors_found=sorted(by_sector.keys()),
        )
        self._cache.set(cache_key, summary, COMPANY_CACHE_TTL)
        return summary

    # ------------------------------------------------------------------
    # 2. Sector lookup
    # ------------------------------------------------------------------

    async def get_sector(self, ticker: str) -> str:
        """Sector string for a ticker. Falls back to 'services' if not found."""
        ctx = await self.get_company_context(ticker)
        return ctx.sector if ctx else "services"

    async def get_sector_by_id(self, company_id: str) -> str:
        """Sector string for a company_id."""
        ctx = await self.get_context_by_id(company_id)
        return ctx.sector if ctx else "services"

    # ------------------------------------------------------------------
    # 3. Market cap percentile
    # ------------------------------------------------------------------

    def get_market_cap_percentile(self, sector: str) -> float:
        """
        Returns market cap percentile for a sector.
        This is the ONLY value that cannot be dynamic —
        CS1 stores no market cap data anywhere.
        Unknown sectors return 0.50 (neutral median).
        """
        key = _normalise(sector)
        return self._mcap.get(key, 0.50)

    # ------------------------------------------------------------------
    # Single company context
    # ------------------------------------------------------------------

    async def get_company_context(self, ticker: str) -> Optional[CompanyContext]:
        """Full CompanyContext for one ticker. Returns None if not found."""
        cache_key = f"ctx:{ticker.upper()}"
        cached = self._cache.get(cache_key)
        if cached:
            return cached

        company = await self._find_by_ticker(ticker)
        if not company:
            return None

        industry_map, weights = await asyncio.gather(
            self._get_industry_map(),
            self._get_weights(),
        )
        ctx = self._build_context(company, industry_map, weights)
        self._cache.set(cache_key, ctx, COMPANY_CACHE_TTL)
        return ctx

    async def get_context_by_id(self, company_id: str) -> Optional[CompanyContext]:
        """Full CompanyContext for one company_id."""
        cache_key = f"ctx_id:{company_id}"
        cached = self._cache.get(cache_key)
        if cached:
            return cached

        try:
            company = await self._get(f"/companies/{company_id}")
        except CS1ClientError:
            return None

        industry_map, weights = await asyncio.gather(
            self._get_industry_map(),
            self._get_weights(),
        )
        ctx = self._build_context(company, industry_map, weights)
        self._cache.set(cache_key, ctx, COMPANY_CACHE_TTL)
        return ctx

    async def get_contexts_batch(
        self,
        tickers: List[str],
        concurrency: int = 5,
    ) -> Dict[str, CompanyContext]:
        """Fetch CompanyContext for multiple tickers concurrently."""
        industry_map, weights = await asyncio.gather(
            self._get_industry_map(),
            self._get_weights(),
        )
        sem = asyncio.Semaphore(concurrency)

        async def _fetch(ticker: str) -> Tuple[str, Optional[CompanyContext]]:
            async with sem:
                company = await self._find_by_ticker(ticker)
                if not company:
                    return ticker, None
                return ticker, self._build_context(company, industry_map, weights)

        results = await asyncio.gather(*[_fetch(t) for t in tickers])
        return {t: ctx for t, ctx in results if ctx is not None}

    async def get_available_sectors(self) -> List[str]:
        """All sectors currently in the CS1 industries table — fully dynamic."""
        imap = await self._get_industry_map()
        return sorted({r.sector for r in imap.values()})

    # ------------------------------------------------------------------
    # Cache control
    # ------------------------------------------------------------------

    def invalidate_cache(self, ticker: Optional[str] = None) -> None:
        if ticker:
            self._cache.invalidate(f"ctx:{ticker.upper()}")
            self._cache.invalidate("companies:all")
        else:
            self._cache.clear()
            self._weights_cache = None

    # ------------------------------------------------------------------
    # Internal: industry map
    # ------------------------------------------------------------------

    async def _get_industry_map(self) -> Dict[str, IndustryRecord]:
        cached = self._cache.get("industry_map")
        if cached:
            return cached

        try:
            page, all_items = 1, []
            while True:
                result = await self._get(
                    "/industries", params={"page": page, "page_size": 100}
                )
                all_items.extend(result.get("items", []))
                if page >= result.get("total_pages", 1):
                    break
                page += 1
        except (CS1ClientError, CS1ConnectionError, CS1TimeoutError) as exc:
            logger.warning(
                "industry_map_unavailable",
                error=str(exc),
                fallback="sector_inferred_from_company_name",
            )
            return {}

        imap: Dict[str, IndustryRecord] = {}
        for item in all_items:
            record = IndustryRecord(
                id       = str(item["id"]),
                name     = item.get("name", ""),
                sector   = _normalise(item.get("sector") or ""),
                h_r_base = float(item.get("h_r_base") or 0.0),
            )
            imap[record.id] = record

        self._cache.set("industry_map", imap, INDUSTRY_CACHE_TTL)
        return imap

    # ------------------------------------------------------------------
    # Internal: weights
    # ------------------------------------------------------------------

    async def _get_weights(self) -> Dict[str, Dict[str, float]]:
        if self._weights_cache:
            return self._weights_cache
        try:
            raw = await self._get("/dimension-weights")
            weights = _parse_weights(raw)
            self._weights_cache = weights
            return weights
        except Exception:
            return FALLBACK_SECTOR_WEIGHTS

    # ------------------------------------------------------------------
    # Internal: find company by ticker (paginated scan)
    # ------------------------------------------------------------------

    async def _find_by_ticker(self, ticker: str) -> Optional[dict]:
        page = 1
        while True:
            result = await self._get(
                "/companies", params={"page": page, "page_size": 100}
            )
            for item in result.get("items", []):
                if (item.get("ticker") or "").upper() == ticker.upper():
                    return item
            if page >= result.get("total_pages", 1):
                return None
            page += 1

    # ------------------------------------------------------------------
    # Internal: HTTP GET with retry + backoff
    # ------------------------------------------------------------------

    async def _get(
        self,
        path: str,
        params: Optional[Dict] = None,
    ) -> Any:
        if not self._http:
            raise CS1ConnectionError(
                "Service not started. Use 'async with CS1CompanyService()'."
            )

        last_exc: Exception = RuntimeError("no attempts made")

        for attempt in range(MAX_RETRIES):
            try:
                resp = await self._http.get(path, params=params)

                if 400 <= resp.status_code < 500:
                    raise CS1ClientError(resp.status_code, _detail(resp))

                if resp.status_code >= 500:
                    last_exc = CS1ClientError(resp.status_code, _detail(resp))
                    await _backoff(attempt)
                    continue

                return resp.json()

            except httpx.TimeoutException as e:
                last_exc = CS1TimeoutError(str(e))
                await _backoff(attempt)
            except httpx.ConnectError as e:
                last_exc = CS1ConnectionError(str(e))
                await _backoff(attempt)

        raise last_exc

    # ------------------------------------------------------------------
    # Internal: build CompanyContext from raw API data
    # ------------------------------------------------------------------

    def _build_context(
        self,
        company: dict,
        industry_map: Dict[str, IndustryRecord],
        weights: Dict[str, Dict[str, float]],
    ) -> CompanyContext:
        industry_id   = str(company.get("industry_id") or "")
        industry      = industry_map.get(industry_id)

        if industry:
            sector        = industry.sector
            h_r_base      = industry.h_r_base
            industry_name = industry.name
        else:
            # /industries unavailable — infer sector from company name so that
            # e.g. "JPMorgan Chase" → "financial_services", "NVIDIA" → "technology"
            sector        = _infer_sector_from_name(company.get("name", ""))
            h_r_base      = 0.0
            industry_name = "(unavailable -- sector inferred from company name)"
            logger.warning(
                "company_industry_not_in_map",
                company_id=company.get("id"),
                ticker=company.get("ticker"),
                industry_id=industry_id,
                inferred_sector=sector,
            )

        ticker = (company.get("ticker") or "").upper()

        return CompanyContext(
            company_id            = str(company["id"]),
            name                  = company.get("name", ""),
            ticker                = ticker,
            industry_id           = industry_id,
            industry_name         = industry_name,
            sector                = sector,
            h_r_base              = h_r_base,
            position_factor       = float(company.get("position_factor") or 0.0),
            market_cap_percentile = self.get_market_cap_percentile(sector),
            dimension_weights     = weights.get(
                sector,
                FALLBACK_SECTOR_WEIGHTS.get(sector, {})
            ),
        )


# ---------------------------------------------------------------------------
# Module helpers
# ---------------------------------------------------------------------------

def _normalise(sector: str) -> str:
    """
    Normalise a sector string to a consistent lowercase key.
    'Financial Services' → 'financial_services'
    'Manufacturing'      → 'manufacturing'
    """
    return sector.lower().strip().replace(" ", "_").replace("-", "_")


def _infer_sector_from_name(name: str) -> str:
    """
    Infer sector from company name when /industries is unavailable.
    Used as fallback in _build_context() when the industry_map is empty.

    Matches against common sector-identifying keywords in the company name.
    Falls back to 'technology' (the most common sector for unknown companies).
    """
    n = name.lower()
    if any(k in n for k in (
        "bank", "financial", "insurance", "asset", "capital",
        "investment", "wealth", "mortgage", "credit", "securities",
        "brokerage", "fund", "trust",
        # Terms common in major financial institution names that lack the obvious
        # keywords above (e.g. "JPMorgan Chase", "Goldman Sachs", "Morgan Stanley"):
        "morgan",     # JP Morgan, Morgan Stanley, Morgan Cazenove, ...
        "sachs",      # Goldman Sachs
        "bancorp",    # NBT Bancorp, Truist Bancorp, First Bancorp, ...
        "bancshares", # First Bancshares, National Bankshares, ...
        "fargo",      # Wells Fargo
    )):
        return "financial_services"
    if any(k in n for k in (
        "pharma", "biotech", "health", "medical", "hospital",
        "therapeutics", "life science", "clinical", "diagnostic",
    )):
        return "healthcare"
    if any(k in n for k in (
        "retail", "consumer goods", "food", "beverage",
        "apparel", "clothing", "grocery", "supermarket",
    )):
        return "retail"
    if any(k in n for k in (
        "manufacturing", "industrial", "auto", "automotive",
        "aerospace", "defense", "chemical", "steel", "materials",
    )):
        return "manufacturing"
    return "technology"


def _detail(response: httpx.Response) -> str:
    try:
        return response.json().get("detail", response.text)
    except Exception:
        return response.text


async def _backoff(attempt: int) -> None:
    await asyncio.sleep(RETRY_BACKOFF_BASE * (2 ** attempt))


def _parse_weights(raw: Dict[str, Any]) -> Dict[str, Dict[str, float]]:
    """
    Parse /dimension-weights response into {sector: {dimension: weight}}.

    CS1 returns DimensionWeightsResponse:
        {"weights": {"data_infrastructure": 0.25, "ai_governance": 0.20, ...}}

    This is a single flat default weights dict — no sector breakdown.
    We use FALLBACK_SECTOR_WEIGHTS for sector-specific weights since
    CS1's /dimension-weights endpoint has no sector differentiation.
    """
    # CS1 actual format: {"weights": {"data_infrastructure": 0.25, ...}}
    if "weights" in raw:
        # CS1 only returns default weights — use sector-specific fallbacks
        return dict(FALLBACK_SECTOR_WEIGHTS)

    # Future format: {"sector_weights": {"technology": {...}, ...}}
    if "sector_weights" in raw:
        result: Dict[str, Dict[str, float]] = {}
        for sector, dims in raw["sector_weights"].items():
            result[sector.lower()] = {k: float(v) for k, v in dims.items()}
        return result

    # {"default_weights": {...}}
    if "default_weights" in raw:
        default = {k: float(v) for k, v in raw["default_weights"].items()}
        return {s: default.copy() for s in FALLBACK_SECTOR_WEIGHTS}

    return dict(FALLBACK_SECTOR_WEIGHTS)