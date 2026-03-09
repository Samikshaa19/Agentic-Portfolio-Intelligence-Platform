"""
tests/cs4/test_gap_analysis.py

Run:
    poetry run pytest tests/cs4/test_gap_analysis.py -v
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.justification.gap_analysis import _identify_gaps, _assess_strength
from app.services.generation.generator import CitedEvidence
from app.services.retrieval.hybrid import RetrievedDocument


def make_doc(content: str) -> RetrievedDocument:
    return RetrievedDocument(
        doc_id="d1", content=content, metadata={}, score=0.8, retrieval_method="hybrid"
    )


def make_cited(relevance: float, keywords: list) -> CitedEvidence:
    return CitedEvidence(
        doc_id="d1", content="some content", source="sec_10k",
        keywords_matched=keywords, relevance_score=relevance,
    )


class TestIdentifyGaps:

    @pytest.mark.asyncio
    async def test_no_gaps_at_level_5(self):
        result = await _identify_gaps("NVDA", "data_infrastructure", 5, [])
        assert result == []

    @pytest.mark.asyncio
    async def test_missing_keywords_reported_as_gaps(self):
        rubric = MagicMock()
        rubric.keywords = ["real-time ML pipelines", "feature store", "data mesh"]

        with patch("app.services.justification.gap_analysis.cs3") as mock_cs3:
            mock_cs3.get_rubric = AsyncMock(return_value=[rubric])
            evidence = [make_doc("we have a feature store deployed")]
            result = await _identify_gaps("NVDA", "data_infrastructure", 4, evidence)

        assert any("real-time ML pipelines" in g for g in result)
        assert any("data mesh" in g for g in result)
        assert not any("feature store" in g for g in result)

    @pytest.mark.asyncio
    async def test_no_gaps_when_all_keywords_present(self):
        rubric = MagicMock()
        rubric.keywords = ["real-time ML pipelines", "feature store"]

        with patch("app.services.justification.gap_analysis.cs3") as mock_cs3:
            mock_cs3.get_rubric = AsyncMock(return_value=[rubric])
            evidence = [make_doc("real-time ML pipelines and feature store are deployed")]
            result = await _identify_gaps("NVDA", "data_infrastructure", 4, evidence)

        assert result == []

    @pytest.mark.asyncio
    async def test_gaps_capped_at_five(self):
        rubric = MagicMock()
        rubric.keywords = ["kw1", "kw2", "kw3", "kw4", "kw5", "kw6", "kw7"]

        with patch("app.services.justification.gap_analysis.cs3") as mock_cs3:
            mock_cs3.get_rubric = AsyncMock(return_value=[rubric])
            result = await _identify_gaps("NVDA", "data_infrastructure", 3, [])

        assert len(result) <= 5

    @pytest.mark.asyncio
    async def test_empty_rubric_returns_no_gaps(self):
        with patch("app.services.justification.gap_analysis.cs3") as mock_cs3:
            mock_cs3.get_rubric = AsyncMock(return_value=[])
            result = await _identify_gaps("NVDA", "data_infrastructure", 2, [])

        assert result == []

    @pytest.mark.asyncio
    async def test_cs3_failure_returns_empty(self):
        with patch("app.services.justification.gap_analysis.cs3") as mock_cs3:
            mock_cs3.get_rubric = AsyncMock(side_effect=Exception("CS3 down"))
            result = await _identify_gaps("NVDA", "data_infrastructure", 3, [])

        assert result == []


class TestAssessStrength:

    def test_empty_evidence_is_weak(self):
        assert _assess_strength([]) == "weak"

    def test_strong_evidence(self):
        cited = [make_cited(0.9, ["kw1", "kw2", "kw3"])]
        assert _assess_strength(cited) == "strong"

    def test_moderate_by_score(self):
        cited = [make_cited(0.6, [])]
        assert _assess_strength(cited) == "moderate"

    def test_moderate_by_keywords(self):
        cited = [make_cited(0.3, ["kw1"])]
        assert _assess_strength(cited) == "moderate"

    def test_weak_evidence(self):
        cited = [make_cited(0.2, [])]
        assert _assess_strength(cited) == "weak"