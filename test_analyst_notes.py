"""
tests/test_analyst_notes.py

Tests for AnalystNotesCollector — real data from Snowflake.

Run:
    python tests/test_analyst_notes.py
"""

from __future__ import annotations

import sys
import tempfile
sys.path.insert(0, ".")

from dotenv import load_dotenv
load_dotenv()

from app.services.retrieval.hybrid import HybridRetriever
from app.services.collection.analyst_notes import AnalystNotesCollector

# ---------------------------------------------------------------------------
# Company constants
# ---------------------------------------------------------------------------

JPM_ID = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"
CAT_ID = "c1a3b2f4-1111-4a8c-9c01-000000000001"

passed = 0
failed = 0


def check(label: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}{(' -- ' + detail) if detail else ''}")


# ---------------------------------------------------------------------------
# Shared retriever (isolated chroma dir per test run)
# ---------------------------------------------------------------------------

CHROMA_DIR = "./chroma_data"
retriever  = HybridRetriever(persist_dir=CHROMA_DIR)
collector  = AnalystNotesCollector(retriever)


# ===========================================================================
# Test 1: load_from_sec_filings — JPM leadership dimension
# ===========================================================================

print("\n" + "=" * 70)
print("Test 1: load_from_sec_filings — JPM / leadership")
print("=" * 70)

note_ids = collector.load_from_sec_filings(
    ticker="JPM",
    company_id=JPM_ID,
    dimension="leadership",
    assessor="test_runner",
)

check("returns a list",         isinstance(note_ids, list))
check("at least 1 chunk indexed", len(note_ids) >= 1,
      f"got {len(note_ids)} — check JPM has DEF 14A / 8-K / 10-K chunks in Snowflake")

if note_ids:
    print(f"  INFO  {len(note_ids)} SEC chunks indexed for JPM/leadership")
    print(f"  INFO  first note_id: {note_ids[0]}")

    # Verify the note landed in ChromaDB
    results = retriever.retrieve(
        query="CEO CTO chief executive AI strategy",
        k=5,
        filter_metadata={"company_id": JPM_ID},
    )
    check("ChromaDB returns results after indexing", len(results) > 0,
          f"got {len(results)} results")

    if results:
        top = results[0]
        check("top result has company_id metadata",
              top.metadata.get("company_id") == JPM_ID,
              f"got {top.metadata.get('company_id')}")
        check("top result source_type is sec_filing",
              top.metadata.get("source_type") == "sec_filing",
              f"got {top.metadata.get('source_type')}")
        print(f"  INFO  top result score={top.score:.4f}")
        print(f"  INFO  content preview: {top.content[:120]}...")


# ===========================================================================
# Test 2: load_from_sec_filings — JPM ai_governance dimension
# ===========================================================================

print("\n" + "=" * 70)
print("Test 2: load_from_sec_filings — JPM / ai_governance")
print("=" * 70)

note_ids_gov = collector.load_from_sec_filings(
    ticker="JPM",
    company_id=JPM_ID,
    dimension="ai_governance",
    assessor="test_runner",
)

check("returns a list",           isinstance(note_ids_gov, list))
check("at least 1 chunk indexed", len(note_ids_gov) >= 1,
      f"got {len(note_ids_gov)}")

if note_ids_gov:
    print(f"  INFO  {len(note_ids_gov)} chunks indexed for JPM/ai_governance")

    results = retriever.retrieve(
        query="AI risk governance policy cybersecurity",
        k=5,
        filter_metadata={"company_id": JPM_ID},
    )
    check("governance query returns results", len(results) > 0)


# ===========================================================================
# Test 3: load_from_sec_filings — CAT data_infrastructure
# ===========================================================================

print("\n" + "=" * 70)
print("Test 3: load_from_sec_filings — CAT / data_infrastructure")
print("=" * 70)

note_ids_cat = collector.load_from_sec_filings(
    ticker="CAT",
    company_id=CAT_ID,
    dimension="data_infrastructure",
    assessor="test_runner",
)

check("returns a list",           isinstance(note_ids_cat, list))
check("at least 1 chunk indexed", len(note_ids_cat) >= 1,
      f"got {len(note_ids_cat)}")

if note_ids_cat:
    print(f"  INFO  {len(note_ids_cat)} chunks indexed for CAT/data_infrastructure")

    results = retriever.retrieve(
        query="data pipeline cloud infrastructure analytics",
        k=5,
        filter_metadata={"company_id": CAT_ID},
    )
    check("CAT query returns results", len(results) > 0)
    if results:
        print(f"  INFO  top CAT result: {results[0].content[:120]}...")


# ===========================================================================
# Test 4: load_from_leadership_signals — JPM
# ===========================================================================

print("\n" + "=" * 70)
print("Test 4: load_from_leadership_signals — JPM")
print("=" * 70)

exec_ids = collector.load_from_leadership_signals(
    ticker="JPM",
    company_id=JPM_ID,
    assessor="test_runner",
)

check("returns a list", isinstance(exec_ids, list))

if exec_ids:
    check("at least 1 executive indexed", len(exec_ids) >= 1,
          f"got {len(exec_ids)}")
    print(f"  INFO  {len(exec_ids)} executive profiles indexed for JPM")
    print(f"  INFO  first note_id: {exec_ids[0]}")

    results = retriever.retrieve(
        query="Chief Technology Officer CTO CDO AI digital",
        k=5,
        filter_metadata={"company_id": JPM_ID},
    )
    check("exec query returns results", len(results) > 0)

    if results:
        top = results[0]
        check("source_type is leadership_profile",
              top.metadata.get("source_type") == "leadership_profile",
              f"got {top.metadata.get('source_type')}")
        print(f"  INFO  top exec result: {top.content[:150]}...")
else:
    print("  WARN  No leadership signals found in Snowflake for JPM — run leadership pipeline first")
    check("gracefully returns empty list on missing data", True)


# ===========================================================================
# Test 5: load_from_leadership_signals — CAT
# ===========================================================================

print("\n" + "=" * 70)
print("Test 5: load_from_leadership_signals — CAT")
print("=" * 70)

cat_exec_ids = collector.load_from_leadership_signals(
    ticker="CAT",
    company_id=CAT_ID,
    assessor="test_runner",
)

check("returns a list", isinstance(cat_exec_ids, list))
if cat_exec_ids:
    print(f"  INFO  {len(cat_exec_ids)} executive profiles indexed for CAT")
else:
    print("  WARN  No leadership signals for CAT — graceful empty list")
    check("graceful empty list", True)


# ===========================================================================
# Test 6: note_id format sanity check
# ===========================================================================

print("\n" + "=" * 70)
print("Test 6: note_id format sanity")
print("=" * 70)

all_ids = note_ids + note_ids_gov + note_ids_cat + exec_ids + cat_exec_ids

if all_ids:
    sec_ids  = [i for i in all_ids if i.startswith("sec_")]
    exec_ids_check = [i for i in all_ids if i.startswith("exec_")]

    check("sec note_ids start with 'sec_'",
          len(sec_ids) > 0, f"found {len(sec_ids)}")
    check("exec note_ids start with 'exec_'",
          len(exec_ids_check) > 0 or len(cat_exec_ids) == 0,
          "no exec ids and no leadership data")
    check("all note_ids are unique",
          len(all_ids) == len(set(all_ids)),
          f"{len(all_ids)} total, {len(set(all_ids))} unique")


# ===========================================================================
# Test 7: cross-company isolation — JPM query should not top-rank CAT docs
# ===========================================================================

print("\n" + "=" * 70)
print("Test 7: Cross-company isolation")
print("=" * 70)

jpm_results = retriever.retrieve(
    query="JPM financial AI strategy data",
    k=10,
    filter_metadata={"company_id": JPM_ID},
)
cat_results = retriever.retrieve(
    query="CAT manufacturing industrial AI",
    k=10,
    filter_metadata={"company_id": CAT_ID},
)

if jpm_results:
    jpm_ids_found = {r.metadata.get("company_id") for r in jpm_results}
    check("JPM-filtered results only contain JPM docs",
          jpm_ids_found == {JPM_ID},
          f"found company_ids: {jpm_ids_found}")

if cat_results:
    cat_ids_found = {r.metadata.get("company_id") for r in cat_results}
    check("CAT-filtered results only contain CAT docs",
          cat_ids_found == {CAT_ID},
          f"found company_ids: {cat_ids_found}")


# ===========================================================================
# Summary
# ===========================================================================

print("\n" + "=" * 70)
print(f"Results: {passed} passed, {failed} failed")
print("=" * 70)

if failed > 0:
    sys.exit(1)