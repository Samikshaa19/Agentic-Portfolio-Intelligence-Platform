"""
Unit tests for CS2 client mapping functions.
Run: python test_cs2_mappings.py
"""
import sys
sys.path.insert(0, ".")

from app.services.integration.cs2_client import (
    SourceType,
    SignalCategory,
    _resolve_source,
)

passed = 0
failed = 0


def check(label: str, input_val: str, expected_source: str, expected_category: str) -> None:
    global passed, failed

    got_source   = SourceType.from_signal_source(input_val)
    got_category = SignalCategory.from_signal_source(input_val)
    source_ok    = got_source.value   == expected_source
    category_ok  = got_category.value == expected_category

    if source_ok and category_ok:
        passed += 1
        print(f"  PASS  {label:40} source={got_source.value:22} category={got_category.value}")
    else:
        failed += 1
        print(f"  FAIL  {label}")
        if not source_ok:
            print(f"        SourceType    expected={expected_source:22} got={got_source.value}")
        if not category_ok:
            print(f"        SignalCategory expected={expected_category:22} got={got_category.value}")


# ---------------------------------------------------------------------------
# Test 1: SignalSource values from app/models/enums.py
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 1: SignalSource values")
print("-" * 70)

check("linkedin",                 "linkedin",                 "job_posting",        "technology_hiring")
check("indeed",                   "indeed",                   "job_posting",        "technology_hiring")
check("LinkedIn_Indeed",          "LinkedIn_Indeed",          "job_posting",        "technology_hiring")
check("glassdoor",                "glassdoor",                "glassdoor_review",   "culture")
check("company_website",          "company_website",          "leadership_signals", "leadership_signals")
check("tech_stack_scrape",        "tech_stack_scrape",        "digital_presence",   "digital_presence")
check("google_patents",           "google_patents",           "patent_uspto",       "innovation_activity")
check("sec_item_1_business",      "sec_item_1_business",      "sec_10k_item_1",     "use_case_portfolio")
check("sec_item_1a_risk_factors", "sec_item_1a_risk_factors", "sec_10k_item_1a",    "ai_governance")
check("sec_item_7_mda",           "sec_item_7_mda",           "sec_10k_item_7",     "leadership_signals")
check("board_composition",        "board_composition",        "board_proxy_def14a", "ai_governance")


# ---------------------------------------------------------------------------
# Test 2: SignalCategory values from app/models/enums.py (fallback path)
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 2: SignalCategory values (fallback path)")
print("-" * 70)

check("technology_hiring",   "technology_hiring",   "job_posting",        "technology_hiring")
check("innovation_activity", "innovation_activity", "patent_uspto",       "innovation_activity")
check("digital_presence",    "digital_presence",    "digital_presence",   "digital_presence")
check("leadership_signals",  "leadership_signals",  "leadership_signals", "leadership_signals")
check("ai_governance",       "ai_governance",       "ai_governance",      "ai_governance")
check("use_case_portfolio",  "use_case_portfolio",  "use_case_portfolio", "use_case_portfolio")
check("culture",             "culture",             "glassdoor_review",   "culture")


# ---------------------------------------------------------------------------
# Test 3: Unknown value returns UNKNOWN for both
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 3: Unknown value")
print("-" * 70)

got_source   = SourceType.from_signal_source("something_random")
got_category = SignalCategory.from_signal_source("something_random")
ok = got_source == SourceType.UNKNOWN and got_category == SignalCategory.UNKNOWN

if ok:
    passed += 1
    print(f"  PASS  unknown value       source=UNKNOWN               category=UNKNOWN")
else:
    failed += 1
    print(f"  FAIL  unknown value       source={got_source.value}    category={got_category.value}")


# ---------------------------------------------------------------------------
# Test 4: _resolve_source uses source field, falls back to category
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 4: _resolve_source()")
print("-" * 70)

sig = {"source": "company_website", "category": "leadership_signals"}
resolved = _resolve_source(sig)
ok = resolved == "company_website"
passed += 1 if ok else 0
failed += 0 if ok else 1
print(f"  {'PASS' if ok else 'FAIL'}  known source=company_website        resolved={resolved}")

sig = {"source": "unknown_source", "category": "leadership_signals"}
resolved = _resolve_source(sig)
ok = resolved == "leadership_signals"
passed += 1 if ok else 0
failed += 0 if ok else 1
print(f"  {'PASS' if ok else 'FAIL'}  unknown source falls back to category resolved={resolved}")


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print(f"Results: {passed} passed, {failed} failed")
print("-" * 70)

if failed > 0:
    sys.exit(1)