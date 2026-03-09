"""
Unit tests for the justification coordinator
Uses mocking — no real API calls or ChromaDB needed.
"""

from __future__ import annotations

import sys
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
sys.path.insert(0, ".")

from app.services.justification.generate_justification import generate_justification
from app.services.generation.generator import ScoreJustification, CitedEvidence
from app.services.retrieval.hybrid import RetrievedDocument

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


SAMPLE_RETRIEVED = [
    RetrievedDocument(
        doc_id="sec1a_jpm_1",
        content="SEC Item 1A: cybersecurity risk, data privacy, regulatory reporting.",
        metadata={"company_id": "JPM", "source": "sec_10k_item_1a", "dimension": "ai_governance"},
        score=0.95,
        retrieval_method="hybrid",
    ),
    RetrievedDocument(
        doc_id="board_jpm_1",
        content="Board proxy DEF 14A: risk oversight committee established.",
        metadata={"company_id": "JPM", "source": "board_proxy_def14a", "dimension": "ai_governance"},
        score=0.85,
        retrieval_method="hybrid",
    ),
]

RUBRIC_KEYWORDS = ["cybersecurity", "data privacy", "risk oversight", "regulatory"]

GAPS = [
    "No evidence of 'AI ethics policy' (Level 5 criterion)",
    "No evidence of 'model risk framework' (Level 5 criterion)",
]

MOCK_SUMMARY = (
    "JPMorgan Chase scores 65/100 (Level 4 - Good) on AI Governance. "
    "SEC Item 1A confirms cybersecurity controls and regulatory reporting. "
    "Board proxy shows risk oversight committee. "
    "Gap: no AI ethics policy documented. Evidence strength: moderate."
)


def _mock_llm_response(text: str):
    response = MagicMock()
    response.choices[0].message.content = text
    return response


def _make_mock_retriever():
    retriever = MagicMock()
    retriever.retrieve.return_value = SAMPLE_RETRIEVED
    return retriever


async def run_tests() -> None:

    print("\n" + "-" * 70)
    print("Test 1: Full pipeline end to end")
    print("-" * 70)

    with patch(
        "app.services.justification.llm_orchestration.router.complete",
        new=AsyncMock(return_value=_mock_llm_response(MOCK_SUMMARY)),
    ):
        result = await generate_justification(
            company_id="JPM",
            dimension="ai_governance",
            score=65.0,
            level=4,
            level_name="Good",
            rubric_criteria="Strong risk controls, cyber policies.",
            rubric_keywords=RUBRIC_KEYWORDS,
            retriever=_make_mock_retriever(),
            gaps=GAPS,
            evidence_strength="moderate",
        )

        check("returns ScoreJustification", isinstance(result, ScoreJustification))
        check("company_id correct",         result.company_id == "JPM")
        check("dimension correct",          result.dimension == "ai_governance")


    print("\n" + "-" * 70)
    print("Test 2: Member B fields — cited_evidence populated")
    print("-" * 70)

    with patch(
        "app.services.justification.llm_orchestration.router.complete",
        new=AsyncMock(return_value=_mock_llm_response(MOCK_SUMMARY)),
    ):
        result = await generate_justification(
            company_id="JPM",
            dimension="ai_governance",
            score=65.0,
            level=4,
            level_name="Good",
            rubric_criteria="Strong risk controls.",
            rubric_keywords=RUBRIC_KEYWORDS,
            retriever=_make_mock_retriever(),
            gaps=GAPS,
            evidence_strength="moderate",
        )

        check("cited_evidence is a list",
              isinstance(result.cited_evidence, list))
        check("cited_evidence not empty",
              len(result.cited_evidence) > 0)
        check("cited_evidence are CitedEvidence objects",
              all(isinstance(e, CitedEvidence) for e in result.cited_evidence))
        check("keywords matched in evidence",
              any(len(e.keywords_matched) > 0 for e in result.cited_evidence))


    print("\n" + "-" * 70)
    print("Test 3: Member A fields — gaps preserved, evidence_strength computed")
    print("-" * 70)

    with patch(
        "app.services.justification.llm_orchestration.router.complete",
        new=AsyncMock(return_value=_mock_llm_response(MOCK_SUMMARY)),
    ):
        result = await generate_justification(
            company_id="JPM",
            dimension="ai_governance",
            score=65.0,
            level=4,
            level_name="Good",
            rubric_criteria="Strong risk controls.",
            rubric_keywords=RUBRIC_KEYWORDS,
            retriever=_make_mock_retriever(),
            gaps=GAPS,
            evidence_strength="moderate",
        )

        check("gaps preserved",
              result.gaps == GAPS)
        # evidence_strength is computed by _assess_strength() from actual cited evidence
        # not from the passed-in default — so we just check it's a valid value
        check("evidence_strength is valid value",
              result.evidence_strength in ["strong", "moderate", "weak"])


    print("\n" + "-" * 70)
    print("Test 4: Member C fields — summary, score, level, level_name filled")
    print("-" * 70)

    with patch(
        "app.services.justification.llm_orchestration.router.complete",
        new=AsyncMock(return_value=_mock_llm_response(MOCK_SUMMARY)),
    ):
        result = await generate_justification(
            company_id="JPM",
            dimension="ai_governance",
            score=65.0,
            level=4,
            level_name="Good",
            rubric_criteria="Strong risk controls.",
            rubric_keywords=RUBRIC_KEYWORDS,
            retriever=_make_mock_retriever(),
            gaps=GAPS,
            evidence_strength="moderate",
        )

        check("score filled",      result.score == 65.0,        f"got {result.score}")
        check("level filled",      result.level == 4,           f"got {result.level}")
        check("level_name filled", result.level_name == "Good", f"got {result.level_name}")
        check("summary filled",    result.summary == MOCK_SUMMARY)
        check("summary non-empty", len(result.summary) > 0)


    print("\n" + "-" * 70)
    print("Test 5: gaps computed by Member A when not provided")
    print("-" * 70)

    with patch(
        "app.services.justification.llm_orchestration.router.complete",
        new=AsyncMock(return_value=_mock_llm_response(MOCK_SUMMARY)),
    ):
        result = await generate_justification(
            company_id="JPM",
            dimension="ai_governance",
            score=65.0,
            level=4,
            level_name="Good",
            rubric_criteria="Strong risk controls.",
            rubric_keywords=RUBRIC_KEYWORDS,
            retriever=_make_mock_retriever(),
        )

        # gaps are now computed by _identify_gaps() — should be a list (may or may not be empty)
        check("gaps is a list",     isinstance(result.gaps, list))
        check("gaps count <= 5",    len(result.gaps) <= 5)


    print("\n" + "-" * 70)
    print("Test 6: Retriever called with correct metadata filter")
    print("-" * 70)

    mock_retriever = _make_mock_retriever()

    with patch(
        "app.services.justification.llm_orchestration.router.complete",
        new=AsyncMock(return_value=_mock_llm_response(MOCK_SUMMARY)),
    ):
        await generate_justification(
            company_id="JPM",
            dimension="ai_governance",
            score=65.0,
            level=4,
            level_name="Good",
            rubric_criteria="Strong risk controls.",
            rubric_keywords=RUBRIC_KEYWORDS,
            retriever=mock_retriever,
            gaps=GAPS,
            evidence_strength="moderate",
        )

        call_kwargs = mock_retriever.retrieve.call_args
        filter_used = call_kwargs.kwargs.get("filter_metadata", {})

        # C uses $and nested filter — check the nested structure
        and_conditions = filter_used.get("$and", [])
        company_filter = any(
            c.get("company_id", {}).get("$eq") == "JPM"
            for c in and_conditions
        )
        dimension_filter = any(
            c.get("dimension", {}).get("$eq") == "ai_governance"
            for c in and_conditions
        )

        check("retriever called once",          mock_retriever.retrieve.call_count == 1)
        check("filter has company_id=JPM",      company_filter, f"got {filter_used}")
        check("filter has dimension=ai_governance", dimension_filter, f"got {filter_used}")


    print("\n" + "-" * 70)
    print(f"Results: {passed} passed, {failed} failed")
    print("-" * 70)

    if failed > 0:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_tests())