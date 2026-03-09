"""

Tests for AnalystNotesCollector.
No Snowflake, no HTTP calls — uses a real HybridRetriever
with a temp ChromaDB directory.

"""

import sys
import tempfile
import shutil
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.retrieval.hybrid import HybridRetriever
from app.services.collection.analyst_notes import (
    AnalystNotesCollector,
    NoteType,
)

passed = 0
failed = 0
tmp_dir = tempfile.mkdtemp()


def check(label: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}{(' -- ' + detail) if detail else ''}")


# ---------------------------------------------------------------------------
# Setup: shared retriever with temp ChromaDB dir
# ---------------------------------------------------------------------------

retriever  = HybridRetriever(persist_dir=tmp_dir)
collector  = AnalystNotesCollector(retriever=retriever)

COMPANY_ID = "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0"  # JPM


# ---------------------------------------------------------------------------
# Test 1: submit_interview
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 1: submit_interview")
print("-" * 60)

note_id = collector.submit_interview(
    company_id=        COMPANY_ID,
    interviewee=       "Mary Callahan Erdoes",
    interviewee_title= "CEO Asset & Wealth Management",
    transcript=        "We have invested heavily in AI infrastructure. "
                       "Our data lakes on AWS are enterprise grade. "
                       "Machine learning models are deployed in production.",
    dimension=         "data_infrastructure",
    assessor=          "test_assessor",
)

check("returns a note_id",        isinstance(note_id, str) and len(note_id) > 0)
check("note_id has interview prefix", note_id.startswith("interview_"))
check("note_id contains company_id",  COMPANY_ID in note_id)


# ---------------------------------------------------------------------------
# Test 2: submit_dd_finding
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 2: submit_dd_finding")
print("-" * 60)

note_id_dd = collector.submit_dd_finding(
    company_id= COMPANY_ID,
    title=      "AI Governance Gap",
    finding=    "No formal AI ethics policy found in data room. "
                "Model risk framework is informal and undocumented.",
    dimension=  "ai_governance",
    severity=   "high",
    assessor=   "test_assessor",
)

check("returns a note_id",           isinstance(note_id_dd, str) and len(note_id_dd) > 0)
check("note_id has dd prefix",       note_id_dd.startswith("dd_"))


# ---------------------------------------------------------------------------
# Test 3: submit_data_room_summary
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 3: submit_data_room_summary")
print("-" * 60)

note_id_dr = collector.submit_data_room_summary(
    company_id=    COMPANY_ID,
    document_name= "Technology Strategy 2025.pdf",
    summary=       "Document outlines cloud-first strategy. "
                   "Snowflake and Databricks are core platforms. "
                   "MLOps roadmap targets Q3 2025 delivery.",
    dimension=     "technology_stack",
    assessor=      "test_assessor",
)

check("returns a note_id",               isinstance(note_id_dr, str) and len(note_id_dr) > 0)
check("note_id has dataroom prefix",     note_id_dr.startswith("dataroom_"))


# ---------------------------------------------------------------------------
# Test 4: submit_management_meeting
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 4: submit_management_meeting")
print("-" * 60)

note_id_mgmt = collector.submit_management_meeting(
    company_id= COMPANY_ID,
    title=      "CTO Meeting — AI Roadmap",
    notes=      "CTO confirmed 300 ML engineers hired in 2024. "
                "PyTorch and TensorFlow are standard frameworks.",
    dimension=  "talent",
    assessor=   "test_assessor",
)

check("returns a note_id",            isinstance(note_id_mgmt, str) and len(note_id_mgmt) > 0)
check("note_id has mgmt prefix",      note_id_mgmt.startswith("mgmt_"))


# ---------------------------------------------------------------------------
# Test 5: submit_site_visit
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 5: submit_site_visit")
print("-" * 60)

note_id_sv = collector.submit_site_visit(
    company_id=   COMPANY_ID,
    title=        "NYC HQ Visit",
    observations= "Observed AI lab with 50+ workstations. "
                  "GPU clusters visible in server room. "
                  "Strong innovation culture evident.",
    dimension=    "culture",
    assessor=     "test_assessor",
)

check("returns a note_id",              isinstance(note_id_sv, str) and len(note_id_sv) > 0)
check("note_id has sitevisit prefix",   note_id_sv.startswith("sitevisit_"))


# ---------------------------------------------------------------------------
# Test 6: notes are searchable in ChromaDB after indexing
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 6: indexed notes are retrievable via HybridRetriever")
print("-" * 60)

results = retriever.retrieve(
    query="AI infrastructure data lakes machine learning",
    k=5,
    filter_metadata={"company_id": COMPANY_ID},
)

check("retriever returns results",          len(results) > 0,
      f"got {len(results)}")
check("interview note is in results",
      any(r.doc_id == note_id for r in results),
      f"ids returned: {[r.doc_id for r in results]}")
check("all results are for correct company",
      all(r.metadata.get("company_id") == COMPANY_ID for r in results))


# ---------------------------------------------------------------------------
# Test 7: source_type metadata is stored correctly
# ---------------------------------------------------------------------------

print("\n" + "-" * 60)
print("Test 7: source_type metadata correct")
print("-" * 60)

interview_result = next(
    (r for r in results if r.doc_id == note_id), None
)
check("interview result found",
      interview_result is not None)

if interview_result:
    check("source_type is interview_transcript",
          interview_result.metadata.get("source_type") == NoteType.INTERVIEW_TRANSCRIPT.value,
          f"got {interview_result.metadata.get('source_type')}")
    check("confidence is 1.0",
          interview_result.metadata.get("confidence") == 1.0,
          f"got {interview_result.metadata.get('confidence')}")
    check("dimension is data_infrastructure",
          interview_result.metadata.get("dimension") == "data_infrastructure",
          f"got {interview_result.metadata.get('dimension')}")


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

shutil.rmtree(tmp_dir, ignore_errors=True)

print("\n" + "-" * 60)
print(f"Results: {passed} passed, {failed} failed")
print("-" * 60)

if failed > 0:
    sys.exit(1)