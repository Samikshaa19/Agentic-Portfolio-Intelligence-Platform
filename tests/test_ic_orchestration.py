"""
tests/test_ic_orchestrator.py

Integration test for ICOrchestrator using real data.
Requires:
  - FastAPI running on localhost:8000
  - JPM signals in Snowflake
  - ChromaDB populated (run scripts/index_cs2_evidence.py first)

Run:
    python tests/test_ic_orchestrator.py
"""

import sys
import asyncio
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.retrieval.hybrid import HybridRetriever
from app.services.workflows.ic_orchestrator import ICOrchestrator, ICMeetingPackage
from app.models.enums import Dimension

passed = 0
failed = 0

TICKER     = "JPM"
CHROMA_DIR = "./chroma_data"


def check(label: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}{(' -- ' + detail) if detail else ''}")


def run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

retriever = HybridRetriever(persist_dir=CHROMA_DIR)
orch      = ICOrchestrator(retriever=retriever)


# ---------------------------------------------------------------------------
# Test 1: Full package for JPM — all 7 dimensions
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print(f"Test 1: Full IC package for {TICKER}")
print("-" * 60)

package = run(orch.prepare_meeting(TICKER))

check("returns ICMeetingPackage",       isinstance(package, ICMeetingPackage))
check("company is JPM",                package.company.ticker == TICKER,
      f"got {package.company.ticker}")
check("assessment is set",             package.assessment is not None)
check("has justifications",            len(package.dimension_justifications) > 0,
      f"got {len(package.dimension_justifications)}")
check("executive_summary non-empty",   len(package.executive_summary) > 0)
check("recommendation is set",         len(package.recommendation) > 0)
check("generated_at is set",           len(package.generated_at) > 0)
check("total_evidence_count >= 0",     package.total_evidence_count >= 0,
      f"got {package.total_evidence_count}")
check("avg_evidence_strength valid",
      package.avg_evidence_strength in ("strong", "moderate", "weak"),
      f"got {package.avg_evidence_strength}")


# ---------------------------------------------------------------------------
# Test 2: Justifications have expected fields
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 2: Justification fields")
print("-" * 60)

for dim_name, j in package.dimension_justifications.items():
    check(f"{dim_name} has summary",
          len(j.summary) > 0,
          f"summary empty for {dim_name}")
    check(f"{dim_name} score is valid",
          0 <= j.score <= 100,
          f"got {j.score}")
    check(f"{dim_name} level is valid",
          1 <= j.level <= 5,
          f"got {j.level}")


# ---------------------------------------------------------------------------
# Test 3: Focus dimensions subset works
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 3: Focus dimensions subset")
print("-" * 60)

focus = [Dimension.AI_GOVERNANCE, Dimension.TALENT]
package_subset = run(orch.prepare_meeting(TICKER, focus_dimensions=focus))

check("only 2 justifications returned",
      len(package_subset.dimension_justifications) == 2,
      f"got {len(package_subset.dimension_justifications)}")
check("ai_governance present",
      Dimension.AI_GOVERNANCE.value in package_subset.dimension_justifications)
check("talent present",
      Dimension.TALENT.value in package_subset.dimension_justifications)


# ---------------------------------------------------------------------------
# Test 4: Recommendation matches score thresholds
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 4: Recommendation matches org_air_score")
print("-" * 60)

score = package.assessment.org_air_score
rec   = package.recommendation

if score >= 70:
    check("high score = PROCEED", "PROCEED" in rec and "CAUTION" not in rec, rec)
elif score >= 50:
    check("mid score = CAUTION",  "CAUTION" in rec, rec)
else:
    check("low score = DILIGENCE", "DILIGENCE" in rec, rec)


# ---------------------------------------------------------------------------
# Test 5: Print summary for visual inspection
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 5: Package summary (visual)")
print("-" * 60)

print(f"\n  Company       : {package.company.name} ({package.company.ticker})")
print(f"  Org-AI-R      : {package.assessment.org_air_score:.1f}")
print(f"  Recommendation: {package.recommendation}")
print(f"  Strengths     : {len(package.key_strengths)}")
print(f"  Risks         : {len(package.key_risks)}")
print(f"  Evidence count: {package.total_evidence_count}")
print(f"  Avg strength  : {package.avg_evidence_strength}")
print(f"\n  Executive Summary:\n  {package.executive_summary}")

check("visual test complete", True)


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print(f"Results: {passed} passed, {failed} failed")
print("-" * 60)

if failed > 0:
    sys.exit(1)