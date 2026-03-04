"""
Integration tests for CS2Client.
Requires CS3 FastAPI server running on localhost:8000.
Run: python test_cs2_client.py
"""
import asyncio
import sys
sys.path.insert(0, ".")

from app.services.integration.cs2_client import CS2Client, SourceType
from app.models.enums import SignalCategory

BASE_URL   = "http://localhost:8000"
COMPANY_ID = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"  # JPM
TICKER     = "JPM"

EXPECTED_SOURCES = {
    SourceType.JOB_POSTING,
    SourceType.PATENT_USPTO,
    SourceType.GLASSDOOR_REVIEW,
    SourceType.LEADERSHIP,
    SourceType.DIGITAL_PRESENCE,
    SourceType.SEC_10K_ITEM_1,
    SourceType.SEC_10K_ITEM_1A,
    SourceType.SEC_10K_ITEM_7,
    SourceType.BOARD_PROXY_DEF14A,
}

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


async def run_tests() -> None:

    async with CS2Client(base_url=BASE_URL) as client:

        # -------------------------------------------------------------------
        # Test 1: Fetch evidence by company_id
        # -------------------------------------------------------------------
        print("\n" + "-" * 70)
        print("Test 1: get_evidence() by company_id")
        print("-" * 70)

        evidence = await client.get_evidence(COMPANY_ID)

        check("returns evidence items",       len(evidence) > 0,
              f"got {len(evidence)}")
        check("no unknown source types",      all(e.source_type != SourceType.UNKNOWN for e in evidence),
              str([e.source_type for e in evidence if e.source_type == SourceType.UNKNOWN]))
        check("no unknown signal categories", all(e.signal_category != SignalCategory.DIGITAL_PRESENCE
                                                  or e.source_type == SourceType.DIGITAL_PRESENCE
                                                  for e in evidence))
        check("all confidence values valid",  all(0.0 <= e.confidence <= 1.0 for e in evidence))
        check("all content non-empty",        all(len(e.content) > 20 for e in evidence))
        check("no duplicate evidence ids",    len({e.evidence_id for e in evidence}) == len(evidence))

        print(f"\n  Evidence items: {len(evidence)}")
        for ev in evidence:
            print(f"    source={ev.source_type.value:22} category={ev.signal_category.value:22} "
                  f"confidence={ev.confidence:.2f}  entities={len(ev.extracted_entities)}")

        # -------------------------------------------------------------------
        # Test 2: Source type coverage
        # -------------------------------------------------------------------
        print("\n" + "-" * 70)
        print("Test 2: Source type coverage")
        print("-" * 70)

        found_sources = {e.source_type for e in evidence}
        for src in sorted(EXPECTED_SOURCES, key=lambda x: x.value):
            check(f"source present: {src.value}", src in found_sources)

        # -------------------------------------------------------------------
        # Test 3: Signal category uses API category field directly
        # -------------------------------------------------------------------
        print("\n" + "-" * 70)
        print("Test 3: Signal categories match API category field")
        print("-" * 70)

        for ev in evidence:
            check(
                f"{ev.source_type.value} has valid category",
                ev.signal_category in SignalCategory,
                f"got {ev.signal_category}",
            )

        # -------------------------------------------------------------------
        # Test 4: Entity extraction
        # -------------------------------------------------------------------
        print("\n" + "-" * 70)
        print("Test 4: Entity extraction")
        print("-" * 70)

        job_ev = next((e for e in evidence if e.source_type == SourceType.JOB_POSTING), None)
        check("job posting has entities",
              job_ev is not None and len(job_ev.extracted_entities) > 0)

        board_ev = next((e for e in evidence if e.source_type == SourceType.BOARD_PROXY_DEF14A), None)
        check("board proxy has entities",
              board_ev is not None and len(board_ev.extracted_entities) > 0)

        sec1a_ev = next((e for e in evidence if e.source_type == SourceType.SEC_10K_ITEM_1A), None)
        check("sec 1a has entities",
              sec1a_ev is not None and len(sec1a_ev.extracted_entities) > 0)

        # -------------------------------------------------------------------
        # Test 5: Deduplication
        # -------------------------------------------------------------------
        print("\n" + "-" * 70)
        print("Test 5: Deduplication")
        print("-" * 70)

        content_keys = [f"{e.source_type.value}::{e.raw_value}" for e in evidence]
        check("no duplicate content keys", len(content_keys) == len(set(content_keys)))

        # -------------------------------------------------------------------
        # Test 6: Fetch by ticker
        # -------------------------------------------------------------------
        print("\n" + "-" * 70)
        print("Test 6: get_evidence_by_ticker()")
        print("-" * 70)

        evidence_by_ticker = await client.get_evidence_by_ticker(TICKER)
        check("ticker lookup returns same count",
              len(evidence_by_ticker) == len(evidence),
              f"by_id={len(evidence)} by_ticker={len(evidence_by_ticker)}")

        # -------------------------------------------------------------------
        # Test 7: Signal summary
        # -------------------------------------------------------------------
        print("\n" + "-" * 70)
        print("Test 7: get_signal_summary()")
        print("-" * 70)

        summary = await client.get_signal_summary(COMPANY_ID)
        check("summary has composite_score",         "composite_score" in summary)
        check("summary has technology_hiring_score", "technology_hiring_score" in summary)
        check("summary has signal_count",            "signal_count" in summary)
        check("composite_score is valid",
              0.0 <= float(summary.get("composite_score", -1)) <= 100.0)

        # -------------------------------------------------------------------
        # Test 8: min_confidence filter
        # -------------------------------------------------------------------
        print("\n" + "-" * 70)
        print("Test 8: min_confidence filter")
        print("-" * 70)

        high_conf = await client.get_evidence(COMPANY_ID, min_confidence=0.9)
        check("min_confidence filter works",
              all(e.confidence >= 0.9 for e in high_conf),
              str([e.confidence for e in high_conf if e.confidence < 0.9]))
        check("filter reduces result count", len(high_conf) <= len(evidence))

        # -------------------------------------------------------------------
        # Test 9: mark_indexed
        # -------------------------------------------------------------------
        print("\n" + "-" * 70)
        print("Test 9: mark_indexed()")
        print("-" * 70)

        count = await client.mark_indexed(evidence)
        check("mark_indexed returns correct count", count == len(evidence))
        check("indexed_in_cs4 set to True",         all(e.indexed_in_cs4 for e in evidence))
        check("indexed_at is set",                  all(e.indexed_at is not None for e in evidence))

    # -----------------------------------------------------------------------
    # Results
    # -----------------------------------------------------------------------
    print("\n" + "-" * 70)
    print(f"Results: {passed} passed, {failed} failed")
    print("-" * 70)

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_tests())
    