"""
exercises/complete_pipeline.py
================================
CS4 End-to-End Pipeline Verification

Runs all 6 stages sequentially and prints real values at each step.

Usage:
    poetry run python exercises/complete_pipeline.py            # default: NVDA
    poetry run python exercises/complete_pipeline.py JPM
    poetry run python exercises/complete_pipeline.py MSFT
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

import httpx

from app.services.integration.cs1_company_service import (
    CS1CompanyService, CompanyContext,
    CS1ClientError, CS1ConnectionError, CS1TimeoutError,
    FALLBACK_SECTOR_WEIGHTS, DEFAULT_MARKET_CAP_PERCENTILES,
)
from app.services.integration.cs2_client import CS2Client
from app.services.integration.cs3_client import CS3Client
from app.services.retrieval.hybrid import HybridRetriever, _matches_filter
from app.services.retrieval.dimension_mapper import (
    get_primary_dimension,
    get_dimension_weights,
)
from app.services.justification.generate_justification import generate_justification
from app.models.enums import Dimension, ScoreLevel, SignalCategory

TICKER     = sys.argv[1].upper() if len(sys.argv) > 1 else "NVDA"
CHROMA_DIR = str(Path(__file__).parent.parent / "chroma_data")
TARGET_DIM = Dimension.DATA_INFRASTRUCTURE
BASE_URL   = "http://localhost:8000"

SEP  = "-" * 70
SEP2 = "=" * 70


async def _get_company_context(ticker: str) -> tuple[CompanyContext, str]:
    """
    Fetch CompanyContext for any ticker without hardcoded company-specific values.

    Primary path:  CS1CompanyService.get_company_context() — resolves sector
                   from the /industries table and weights from /dimension-weights.
    Fallback path: When /industries returns 5xx (e.g. Redis unavailable after
                   MAX_RETRIES attempts), falls back to a /companies-only scan.
                   Sector defaults to "services" — CS1's own default when
                   industry lookup fails (see _build_context in cs1_company_service.py).
                   Weights come from FALLBACK_SECTOR_WEIGHTS in cs1_company_service.py.
                   No company-specific hardcoding anywhere in this file.
    """
    # Primary path: full CS1 service (sector from /industries table)
    try:
        async with CS1CompanyService(base_url=f"{BASE_URL}/api/v1") as svc:
            ctx = await svc.get_company_context(ticker)
        if ctx is None:
            raise ValueError(f"Ticker {ticker} not found in CS1")
        return ctx, "CS1CompanyService (sector resolved from /industries)"
    except CS1ClientError as exc:
        if exc.status_code < 500:
            raise  # 4xx is a real client error — propagate
        fallback_reason = f"CS1ClientError {exc.status_code} (likely /industries Redis unavailable)"
    except (CS1ConnectionError, CS1TimeoutError) as exc:
        fallback_reason = repr(exc)

    # Fallback: /companies-only scan; sector unknown -> CS1 default "services"
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as http:
        page, company_raw = 1, None
        while company_raw is None:
            resp = await http.get(
                "/api/v1/companies", params={"page": page, "page_size": 100}
            )
            resp.raise_for_status()
            data = resp.json()
            for item in data.get("items", []):
                if (item.get("ticker") or "").upper() == ticker.upper():
                    company_raw = item
                    break
            if company_raw is None:
                if page >= data.get("total_pages", 1):
                    raise ValueError(f"Ticker {ticker} not found in CS1")
                page += 1

    # Sector cannot be determined without /industries; use CS1's own fallback
    # default ("services") — the same value _build_context() returns when the
    # industry_id is not present in the industry map.
    sector  = "services"
    weights = FALLBACK_SECTOR_WEIGHTS.get(sector, FALLBACK_SECTOR_WEIGHTS["services"])
    mcap    = DEFAULT_MARKET_CAP_PERCENTILES.get(sector, 0.50)

    ctx = CompanyContext(
        company_id            = str(company_raw["id"]),
        name                  = company_raw.get("name", ""),
        ticker                = ticker.upper(),
        industry_id           = str(company_raw.get("industry_id", "")),
        industry_name         = "(unavailable -- /industries returned 500)",
        sector                = sector,
        h_r_base              = 0.0,
        position_factor       = float(company_raw.get("position_factor") or 0.0),
        market_cap_percentile = mcap,
        dimension_weights     = {k: float(v) for k, v in weights.items()},
    )
    return ctx, f"fallback -- /industries unavailable ({fallback_reason})"


async def main() -> None:
    print(SEP2)
    print(f"  CS4 COMPLETE PIPELINE -- {TICKER}")
    print(SEP2)

    # ------------------------------------------------------------------
    # STAGE 1 -- CS1: Company Lookup
    # ------------------------------------------------------------------
    print(f"\n[CS1] STAGE 1 -- Company Lookup")
    print(SEP)

    company, cs1_source = await _get_company_context(TICKER)

    print(f"  Endpoint:              GET {BASE_URL}/api/v1/companies (paginated scan by ticker)")
    print(f"  Source:                {cs1_source}")
    print(f"  company_id:            {company.company_id}")
    print(f"  name:                  {company.name}")
    print(f"  ticker:                {company.ticker}")
    print(f"  sector:                {company.sector}")
    print(f"  industry_id:           {company.industry_id}")
    print(f"  industry_name:         {company.industry_name}")
    print(f"  position_factor:       {company.position_factor}  <- CS1 /companies table")
    print(f"  market_cap_percentile: {company.market_cap_percentile}  <- DEFAULT_MARKET_CAP_PERCENTILES[sector]")
    print(f"  dimension_weights:     {dict(list(company.dimension_weights.items())[:4])} ...")

    # ------------------------------------------------------------------
    # STAGE 2 -- CS3: Scores + Rubric
    # ------------------------------------------------------------------
    print(f"\n[CS3] STAGE 2 -- Dimension Scores + Rubric")
    print(SEP)

    cs3 = CS3Client(base_url=BASE_URL)
    assessment = await cs3.get_assessment(company.company_id)

    print(f"  Endpoint:              GET {BASE_URL}/api/v1/scoring/companies/{company.company_id}/org-air")
    print(f"  org_air_score:         {assessment.org_air_score:.4f}")
    print(f"  vr_score:              {assessment.vr_score:.4f}")
    print(f"  hr_score:              {assessment.hr_score:.4f}")
    print(f"  ci:                    [{assessment.confidence_interval[0]:.2f}, {assessment.confidence_interval[1]:.2f}]")
    print()
    print(f"  {'Dimension':<25} {'Score':>7}  {'Level':>5}  {'Label'}")
    print(f"  {'='*25} {'='*7}  {'='*5}  {'='*12}")
    for dim, ds in assessment.dimension_scores.items():
        lv = ScoreLevel.from_score(float(ds.score))
        print(f"  {dim.value:<25} {float(ds.score):>7.2f}  L{lv.value}     {lv.name_label}")

    dim_score = assessment.dimension_scores.get(TARGET_DIM)
    if dim_score is None:
        print(f"\n  ERROR: {TARGET_DIM.value} not in assessment"); return

    level           = ScoreLevel.from_score(float(dim_score.score))
    rubric_list     = await cs3.get_rubric(TARGET_DIM)
    rubric          = next((r for r in rubric_list if r.level == level),
                           rubric_list[0] if rubric_list else None)
    rubric_keywords = rubric.keywords if rubric else []
    rubric_criteria = ", ".join(rubric_keywords)

    print(f"\n  Focus:                 {TARGET_DIM.value}")
    print(f"  Score:                 {float(dim_score.score):.2f}  -> Level {level.value} ({level.name_label})")
    print(f"  CI:                    [{dim_score.confidence_interval[0]:.2f}, {dim_score.confidence_interval[1]:.2f}]")
    print(f"  Rubric source:         LOCAL constants -- app/services/shared/constants.py (no HTTP)")
    print(f"  Rubric keywords (L{level.value}):  {rubric_keywords}")

    await cs3.close()

    # ------------------------------------------------------------------
    # STAGE 3 -- CS2: Evidence Fetch + DimensionMapper
    # ------------------------------------------------------------------
    print(f"\n[CS2] STAGE 3 -- Evidence Fetch + DimensionMapper")
    print(SEP)

    async with CS2Client(base_url=BASE_URL) as cs2:
        evidence_list = await cs2.get_evidence(company.company_id)

    print(f"  Endpoint:              GET {BASE_URL}/api/v1/signals/companies/{company.company_id}")
    print(f"  Total evidence items:  {len(evidence_list)}")

    from collections import Counter
    by_source   = Counter(e.source_type.value     for e in evidence_list)
    by_category = Counter(e.signal_category.value for e in evidence_list)
    confs       = [e.confidence for e in evidence_list]
    print(f"  By source_type:        {dict(by_source)}")
    print(f"  By signal_category:    {dict(by_category)}")
    if confs:
        print(f"  Confidence:            min={min(confs):.2f}  max={max(confs):.2f}  avg={sum(confs)/len(confs):.2f}")

    print()
    print(f"  DimensionMapper -- signal_category -> primary_dim (weights):")
    print(f"  {'Signal Category':<25} {'Primary Dim':<22} Weights")
    print(f"  {'='*25} {'='*22} {'='*40}")
    for cat in sorted(by_category.keys()):
        try:
            sc = SignalCategory(cat)
        except ValueError:
            continue
        w    = get_dimension_weights(sc)
        pd   = get_primary_dimension(sc)
        wsum = sum(w.values())
        top  = sorted(w.items(), key=lambda x: x[1], reverse=True)
        wstr = "  ".join(f"{d.value.split('_')[0]}:{v:.2f}" for d, v in top)
        print(f"  {cat:<25} {pd.value:<22} [{wstr}]  sum={wsum:.2f}")

    if evidence_list:
        ev = evidence_list[0]
        print(f"\n  Sample evidence item 1:")
        print(f"    evidence_id:     {ev.evidence_id}")
        print(f"    company_id:      {ev.company_id}")
        print(f"    source_type:     {ev.source_type.value}")
        print(f"    signal_category: {ev.signal_category.value}")
        print(f"    confidence:      {ev.confidence}")
        print(f"    fiscal_year:     {ev.fiscal_year}")
        print(f"    source_url:      {ev.source_url or '(none)'}")
        print(f"    content:         {ev.content[:130]}...")
    if len(evidence_list) > 1:
        ev2 = evidence_list[1]
        print(f"\n  Sample evidence item 2:")
        print(f"    evidence_id:     {ev2.evidence_id}")
        print(f"    source_type:     {ev2.source_type.value}")
        print(f"    signal_category: {ev2.signal_category.value}")
        print(f"    confidence:      {ev2.confidence}")
        print(f"    content:         {ev2.content[:130]}...")

    # ------------------------------------------------------------------
    # STAGE 4 -- ChromaDB: Verify Index
    # ------------------------------------------------------------------
    print(f"\n[CS4] STAGE 4 -- ChromaDB Index Verification")
    print(SEP)

    retriever  = HybridRetriever(persist_dir=CHROMA_DIR)
    total_docs = retriever._collection.count()

    print(f"  persist_dir:           {CHROMA_DIR}")
    print(f"  collection:            pe_evidence  (hnsw:space=cosine)")
    print(f"  encoder:               all-MiniLM-L6-v2  (384-dim embeddings)")
    print(f"  BM25 corpus size:      {len(retriever._corpus)} docs  <- rehydrated from ChromaDB at init")
    print(f"  Total docs in index:   {total_docs}")

    # Sample ChromaDB doc
    s = retriever._collection.get(limit=1, include=["metadatas", "documents"])
    if s["ids"]:
        print(f"\n  Sample ChromaDB document:")
        print(f"    doc_id:    {s['ids'][0]}")
        print(f"    content:   {s['documents'][0][:110]}...")
        print(f"    metadata:  {s['metadatas'][0]}")

    # Docs for this company + TARGET_DIM
    di = retriever._collection.get(
        where={"$and": [
            {"company_id": {"$eq": company.company_id}},
            {"dimension":  {"$eq": TARGET_DIM.value}},
        ]},
        limit=3, include=["metadatas"],
    )
    print(f"\n  Docs for {company.ticker}/{TARGET_DIM.value}: {len(di['ids'])} found (showing up to 3)")
    for doc_id, meta in zip(di["ids"][:3], di["metadatas"][:3]):
        print(f"    {doc_id[:36]}  src={meta.get('source_type')}  conf={meta.get('confidence')}")
    if not di["ids"]:
        print(f"    (none -- {company.ticker} has not been indexed into ChromaDB)")
        print(f"    To index: uncomment {company.ticker} in scripts/index_cs2_evidence.py and re-run")

    # Write path verification
    print(f"\n  WRITE PATH:")
    print(f"    collection.add(ids=[...], embeddings=encoder.encode(contents).tolist(),")
    print(f"                   documents=[...], metadatas=[...])")
    print(f"    embedding dim:  384  (all-MiniLM-L6-v2 output)")
    print(f"    hnsw:space:     cosine  (1 - distance = similarity score)")
    print(f"    SQLite file:    ./chroma_data/chroma.sqlite3")

    # ------------------------------------------------------------------
    # STAGE 5 -- Hybrid Retrieval
    # ------------------------------------------------------------------
    print(f"\n[CS4] STAGE 5 -- Hybrid Retrieval (Dense + BM25 + RRF)")
    print(SEP)

    query       = " ".join(rubric_keywords[:5]) if rubric_keywords else TARGET_DIM.value.replace("_", " ")
    filter_meta = {
        "$and": [
            {"company_id": {"$eq": company.company_id}},
            {"dimension":  {"$eq": TARGET_DIM.value}},
        ]
    }

    print(f"  Query string:          \"{query}\"")
    print(f"  filter_metadata:       {{\"$and\": [{{\"company_id\": {{\"$eq\": \"{company.company_id}\"}}}}, {{\"dimension\": {{\"$eq\": \"{TARGET_DIM.value}\"}}}}]}}")
    print(f"  dense_weight:          {retriever.dense_weight}   sparse_weight: {retriever.sparse_weight}")
    print(f"  rrf_k:                 {retriever.rrf_k}   RRF formula: weight / (rrf_k + rank + 1)")

    results = retriever.retrieve(query=query, k=10, filter_metadata=filter_meta)

    print(f"\n  Results returned:      {len(results)}")
    if results:
        print(f"\n  {'#':<3} {'doc_id[:36]':<38} {'method':<8} {'rrf_score':>10}  dim/src")
        print(f"  {'='*3} {'='*38} {'='*8} {'='*10}  {'='*35}")
        for i, r in enumerate(results[:10], 1):
            print(
                f"  {i:<3} {r.doc_id[:36]:<38} {r.retrieval_method:<8} {r.score:>10.6f}"
                f"  {r.metadata.get('dimension','')}/{r.metadata.get('source_type','')}"
            )
    else:
        print(f"  (no results -- {company.ticker} has no documents in ChromaDB)")

    # BM25 contribution
    sparse_raw      = retriever.sparse_retrieve(query, n=30)
    sparse_filtered = [r for r in sparse_raw if _matches_filter(r.metadata, filter_meta)]
    print(f"\n  BM25 raw:              {len(sparse_raw)} docs (full corpus, unfiltered)")
    print(f"  BM25 after filter:     {len(sparse_filtered)} docs (company + dimension match)")
    for r in sparse_filtered[:3]:
        print(f"    {r.doc_id[:36]}  BM25={r.score:.4f}  src={r.metadata.get('source_type')}")

    # Dense contribution
    dense_results = retriever.dense_retrieve(query, n=10, filter_metadata=filter_meta)
    print(f"\n  Dense (ChromaDB):      {len(dense_results)} docs")
    for r in dense_results[:3]:
        print(f"    {r.doc_id[:36]}  cosine_sim={r.score:.4f}")

    # ------------------------------------------------------------------
    # STAGE 6 -- Justification Generation
    # ------------------------------------------------------------------
    print(f"\n[CS4] STAGE 6 -- Justification Generation")
    print(SEP)
    print(f"  Dimension:             {TARGET_DIM.value}")
    print(f"  Score:                 {float(dim_score.score):.2f}  Level {level.value} ({level.name_label})")
    print(f"  rubric_keywords:       {rubric_keywords}")
    print()
    print("  Running generate_justification()...")

    try:
        just = await generate_justification(
            company_id=      company.company_id,
            dimension=       TARGET_DIM.value,
            score=           float(dim_score.score),
            level=           level.value,
            level_name=      level.name_label,
            rubric_criteria= rubric_criteria,
            rubric_keywords= rubric_keywords,
            retriever=       retriever,
        )

        print(f"\n  cited_evidence count:  {len(just.cited_evidence)}")
        for i, ce in enumerate(just.cited_evidence, 1):
            print(f"    {i}. [{ce.source}]  kw_matched={ce.keywords_matched}  rel={ce.relevance_score:.4f}")

        print(f"\n  gaps identified:       {len(just.gaps)}")
        for gap in just.gaps[:5]:
            print(f"    - {gap}")

        print(f"\n  evidence_strength:     {just.evidence_strength}")
        print(f"  score:                 {just.score}")
        print(f"  level:                 {just.level}")
        print(f"  level_name:            {just.level_name}")

        print(f"\n  LLM summary (first 400 chars):")
        print(f"  {just.summary[:400]}")
        if len(just.summary) > 400:
            print(f"  ... ({len(just.summary)} chars total)")

    except Exception as exc:
        print(f"  ERROR: {exc}")
        import traceback; traceback.print_exc()

    # ------------------------------------------------------------------
    # DONE
    # ------------------------------------------------------------------
    print()
    print(SEP2)
    print(f"  PIPELINE COMPLETE -- {TICKER}")
    print(SEP2)


if __name__ == "__main__":
    asyncio.run(main())
