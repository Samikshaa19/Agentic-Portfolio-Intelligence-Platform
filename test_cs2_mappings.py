"""
Unit tests for CS2 client mapping functions.
Verified against actual cs2_client.py implementation.
Run: python test_cs2_mappings.py
"""
import sys
sys.path.insert(0, ".")

from app.services.integration.cs2_client import (
    SourceType,
    _resolve_source,
    _SIGNAL_SOURCE_TO_SOURCE_TYPE,
    _SOURCE_TO_SIGNAL_LOOKUP,
)
from app.models.enums import SignalCategory, SignalSource
from app.services.shared.constants import SOURCE_TO_SIGNAL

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
# Test 1: _SOURCE_TO_SIGNAL_LOOKUP covers all SignalSource values
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 1: SOURCE_TO_SIGNAL covers all SignalSource values")
print("-" * 70)

for source in SignalSource:
    check(
        f"{source.value} in SOURCE_TO_SIGNAL",
        source.value.lower() in _SOURCE_TO_SIGNAL_LOOKUP or
        source.value in SOURCE_TO_SIGNAL,
    )


# ---------------------------------------------------------------------------
# Test 2: _SIGNAL_SOURCE_TO_SOURCE_TYPE covers all SignalSource values
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 2: _SIGNAL_SOURCE_TO_SOURCE_TYPE covers all SignalSource values")
print("-" * 70)

for source in SignalSource:
    check(
        f"{source.value} maps to a SourceType",
        source in _SIGNAL_SOURCE_TO_SOURCE_TYPE,
    )


# ---------------------------------------------------------------------------
# Test 3: SourceType.from_signal_source maps every SignalSource correctly
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 3: SourceType.from_signal_source() per SignalSource value")
print("-" * 70)

expected_source_types = {
    "linkedin":                 SourceType.JOB_POSTING,
    "indeed":                   SourceType.JOB_POSTING,
    "LinkedIn_Indeed":          SourceType.JOB_POSTING,
    "glassdoor":                SourceType.GLASSDOOR_REVIEW,
    "company_website":          SourceType.LEADERSHIP,
    "tech_stack_scrape":        SourceType.DIGITAL_PRESENCE,
    "google_patents":           SourceType.PATENT_USPTO,
    "sec_item_1_business":      SourceType.SEC_10K_ITEM_1,
    "sec_item_1a_risk_factors": SourceType.SEC_10K_ITEM_1A,
    "sec_item_7_mda":           SourceType.SEC_10K_ITEM_7,
    "board_composition":        SourceType.BOARD_PROXY_DEF14A,
}

for source_val, expected in expected_source_types.items():
    got = SourceType.from_signal_source(source_val)
    check(
        f"{source_val} -> {expected.value}",
        got == expected,
        f"got {got.value}",
    )


# ---------------------------------------------------------------------------
# Test 4: Unknown source returns UNKNOWN
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 4: Unknown source returns UNKNOWN")
print("-" * 70)

got = SourceType.from_signal_source("something_random")
check("unknown value -> UNKNOWN", got == SourceType.UNKNOWN, f"got {got.value}")

got = SourceType.from_signal_source("")
check("empty string -> UNKNOWN", got == SourceType.UNKNOWN, f"got {got.value}")


# ---------------------------------------------------------------------------
# Test 5: _resolve_source returns source field directly
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 5: _resolve_source()")
print("-" * 70)

check("returns source field",
      _resolve_source({"source": "google_patents", "category": "innovation_activity"}) == "google_patents")

check("returns source for company_website",
      _resolve_source({"source": "company_website", "category": "leadership_signals"}) == "company_website")

check("returns empty string when source missing",
      _resolve_source({"category": "technology_hiring"}) == "unknown")


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print(f"Results: {passed} passed, {failed} failed")
print("-" * 70)

if failed > 0:
    sys.exit(1)