import sys
sys.path.insert(0, ".")

from app.services.retrieval.dimension_mapper import SOURCE_TO_CATEGORY, get_category_for_source
from app.models.enums import SignalCategory
from app.services.integration.cs2_client import SourceType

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
# Test 1: Every SourceType except UNKNOWN is mapped
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 1: All SourceTypes are mapped")
print("-" * 70)

for source_type in SourceType:
    if source_type == SourceType.UNKNOWN:
        continue
    check(f"{source_type.value} is mapped", source_type in SOURCE_TO_CATEGORY)


# ---------------------------------------------------------------------------
# Test 2: Each source maps to the correct SignalCategory
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 2: Correct SignalCategory per SourceType")
print("-" * 70)

expected = {
    SourceType.JOB_POSTING:        SignalCategory.TECHNOLOGY_HIRING,
    SourceType.PATENT_USPTO:       SignalCategory.INNOVATION_ACTIVITY,
    SourceType.DIGITAL_PRESENCE:   SignalCategory.DIGITAL_PRESENCE,
    SourceType.SEC_10K_ITEM_1:     SignalCategory.USE_CASE_PORTFOLIO,
    SourceType.SEC_10K_ITEM_1A:    SignalCategory.AI_GOVERNANCE,
    SourceType.SEC_10K_ITEM_7:     SignalCategory.LEADERSHIP_SIGNALS,
    SourceType.GLASSDOOR_REVIEW:   SignalCategory.CULTURE,
    SourceType.BOARD_PROXY_DEF14A: SignalCategory.AI_GOVERNANCE,
    SourceType.LEADERSHIP:         SignalCategory.LEADERSHIP_SIGNALS,
    SourceType.AI_GOVERNANCE:      SignalCategory.AI_GOVERNANCE,
    SourceType.USE_CASE_PORTFOLIO: SignalCategory.USE_CASE_PORTFOLIO,
}

for source_type, expected_cat in expected.items():
    got = get_category_for_source(source_type)
    check(
        f"{source_type.value} -> {expected_cat.value}",
        got == expected_cat,
        f"got {got.value}",
    )


# ---------------------------------------------------------------------------
# Test 3: Both governance sources map to AI_GOVERNANCE
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 3: Governance sources")
print("-" * 70)

check("sec_10k_item_1a -> ai_governance",
      get_category_for_source(SourceType.SEC_10K_ITEM_1A) == SignalCategory.AI_GOVERNANCE)
check("board_proxy_def14a -> ai_governance",
      get_category_for_source(SourceType.BOARD_PROXY_DEF14A) == SignalCategory.AI_GOVERNANCE)


# ---------------------------------------------------------------------------
# Test 4: Both leadership sources map to LEADERSHIP_SIGNALS
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 4: Leadership sources")
print("-" * 70)

check("sec_10k_item_7 -> leadership_signals",
      get_category_for_source(SourceType.SEC_10K_ITEM_7) == SignalCategory.LEADERSHIP_SIGNALS)
check("leadership_signals -> leadership_signals",
      get_category_for_source(SourceType.LEADERSHIP) == SignalCategory.LEADERSHIP_SIGNALS)


# ---------------------------------------------------------------------------
# Test 5: Unknown source fallback
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 5: Unknown source fallback")
print("-" * 70)

got = get_category_for_source(SourceType.UNKNOWN)
check("UNKNOWN falls back to DIGITAL_PRESENCE",
      got == SignalCategory.DIGITAL_PRESENCE,
      f"got {got.value}")


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print(f"Results: {passed} passed, {failed} failed")
print("-" * 70)

if failed > 0:
    sys.exit(1)