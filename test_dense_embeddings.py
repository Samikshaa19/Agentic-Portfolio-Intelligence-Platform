"""

Tests ChromaDB indexing and dense retrieval.

"""

from __future__ import annotations

import sys
import shutil
import tempfile
sys.path.insert(0, ".")

from app.services.retrieval.hybrid import HybridRetriever, RetrievedDocument

passed = 0
failed = 0

TEST_DIR = tempfile.mkdtemp()  # isolated chroma dir per test run

SAMPLE_DOCS = [
    {
        "doc_id":   "job_jpm_1",
        "content":  "[JOB_POSTING] Evidence for JPM. 129 AI jobs. Skills: pytorch, tensorflow, mlops.",
        "metadata": {"company_id": "jpm", "source_type": "job_posting",
                     "dimension": "talent_skills", "confidence": 0.95},
    },
    {
        "doc_id":   "patent_jpm_1",
        "content":  "[PATENT_USPTO] Evidence for JPM. 4 AI patents. Categories: machine_learning.",
        "metadata": {"company_id": "jpm", "source_type": "patent_uspto",
                     "dimension": "technology_stack", "confidence": 0.90},
    },
    {
        "doc_id":   "sec1a_jpm_1",
        "content":  "[SEC_10K_ITEM_1A] Evidence for JPM. Cybersecurity risk factors. AI governance keywords.",
        "metadata": {"company_id": "jpm", "source_type": "sec_10k_item_1a",
                     "dimension": "ai_governance", "confidence": 0.95},
    },
    {
        "doc_id":   "glassdoor_jpm_1",
        "content":  "[GLASSDOOR_REVIEW] Evidence for JPM. 17 reviews. Innovation culture signals.",
        "metadata": {"company_id": "jpm", "source_type": "glassdoor_review",
                     "dimension": "culture_change", "confidence": 0.67},
    },
    {
        "doc_id":   "job_cat_1",
        "content":  "[JOB_POSTING] Evidence for CAT. 5 AI jobs. Skills: python, sql.",
        "metadata": {"company_id": "cat", "source_type": "job_posting",
                     "dimension": "talent_skills", "confidence": 0.80},
    },
]


def check(label: str, condition: bool, detail: str = "") -> None:
    global passed, failed
    if condition:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}{(' -- ' + detail) if detail else ''}")


retriever = HybridRetriever(persist_dir=TEST_DIR)
retriever.index_documents(SAMPLE_DOCS)


# ---------------------------------------------------------------------------
# Test 1: ChromaDB collection was created and populated
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 1: ChromaDB collection created and populated")
print("-" * 70)

count = retriever._collection.count()
check("collection has correct document count",
      count == len(SAMPLE_DOCS),
      f"expected {len(SAMPLE_DOCS)}, got {count}")

check("encoder is loaded",
      retriever._encoder is not None)

check("collection name is pe_evidence",
      retriever._collection.name == "pe_evidence")


# ---------------------------------------------------------------------------
# Test 2: Dense retrieval returns results
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 2: dense_retrieve() returns results")
print("-" * 70)

results = retriever.dense_retrieve("machine learning hiring talent", n=3)

check("returns results",             len(results) > 0,
      f"got {len(results)}")
check("returns correct count",       len(results) == 3,
      f"got {len(results)}")
check("results are RetrievedDocument", all(isinstance(r, RetrievedDocument) for r in results))
check("retrieval method is dense",   all(r.retrieval_method == "dense" for r in results))
check("scores are between 0 and 1",  all(0.0 <= r.score <= 1.0 for r in results),
      str([r.score for r in results]))


# ---------------------------------------------------------------------------
# Test 3: Semantic relevance — job posting ranks high for talent query
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 3: Semantic relevance")
print("-" * 70)

results = retriever.dense_retrieve("AI hiring skills pytorch tensorflow", n=5)
top_ids = [r.doc_id for r in results]

check("job posting appears in top results",
      "job_jpm_1" in top_ids or "job_cat_1" in top_ids,
      f"top ids: {top_ids}")

results = retriever.dense_retrieve("cybersecurity governance risk factors", n=3)
top_ids = [r.doc_id for r in results]
check("sec 1a appears in top results for governance query",
      "sec1a_jpm_1" in top_ids,
      f"top ids: {top_ids}")


# ---------------------------------------------------------------------------
# Test 4: Metadata filter by company_id
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 4: Metadata filtering by company_id")
print("-" * 70)

jpm_results = retriever.dense_retrieve(
    "AI jobs hiring",
    n=5,
    filter_metadata={"company_id": "jpm"},
)
check("all results are for JPM",
      all(r.metadata["company_id"] == "jpm" for r in jpm_results),
      str([r.metadata["company_id"] for r in jpm_results]))

cat_results = retriever.dense_retrieve(
    "AI jobs hiring",
    n=5,
    filter_metadata={"company_id": "cat"},
)
check("all results are for CAT",
      all(r.metadata["company_id"] == "cat" for r in cat_results),
      str([r.metadata["company_id"] for r in cat_results]))


# ---------------------------------------------------------------------------
# Test 5: Metadata filter by dimension
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 5: Metadata filtering by dimension")
print("-" * 70)

talent_results = retriever.dense_retrieve(
    "hiring skills",
    n=5,
    filter_metadata={"dimension": "talent_skills"},
)
check("all results have talent_skills dimension",
      all(r.metadata["dimension"] == "talent_skills" for r in talent_results),
      str([r.metadata["dimension"] for r in talent_results]))


# ---------------------------------------------------------------------------
# Test 6: Metadata is preserved correctly
# ---------------------------------------------------------------------------
print("\n" + "-" * 70)
print("Test 6: Metadata preserved in ChromaDB")
print("-" * 70)

results = retriever.dense_retrieve("patents innovation", n=1,
                                    filter_metadata={"source_type": "patent_uspto"})
if results:
    check("source_type metadata preserved",
          results[0].metadata["source_type"] == "patent_uspto")
    check("company_id metadata preserved",
          results[0].metadata["company_id"] == "jpm")
    check("confidence metadata preserved",
          results[0].metadata["confidence"] == 0.90)
else:
    check("patent result found", False, "no results returned")


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------
shutil.rmtree(TEST_DIR, ignore_errors=True)

print("\n" + "-" * 70)
print(f"Results: {passed} passed, {failed} failed")
print("-" * 70)

if failed > 0:
    sys.exit(1)