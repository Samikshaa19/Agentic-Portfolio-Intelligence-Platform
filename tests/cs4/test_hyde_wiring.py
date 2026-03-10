"""
tests/cs4/test_hyde_wiring.py
Tests that HyDERetriever is correctly wired into generate_justification().

Strategy:
  - Real HybridRetriever with in-memory ChromaDB (tmp_path)
  - LLM router is mocked — no real API calls
  - generate_justification() is called with a HyDERetriever
  - We verify HyDE's hypothesis was used by checking the mock was called

Run:
    poetry run pytest tests/cs4/test_hyde_wiring.py -v
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from pathlib import Path

from app.services.retrieval.hybrid import HybridRetriever, HyDERetriever
from app.services.justification.generate_justification import generate_justification

# ── Sample documents to index ─────────────────────────────────────────────────
SAMPLE_DOCS = [
    {
        "doc_id": "d1",
        "content": "board established AI ethics committee with third-party audit rights model explainability",
        "metadata": {"company_id": "NVDA", "dimension": "ai_governance"},
    },
    {
        "doc_id": "d2",
        "content": "responsible AI framework bias testing quarterly review oversight policy",
        "metadata": {"company_id": "NVDA", "dimension": "ai_governance"},
    },
    {
        "doc_id": "d3",
        "content": "data lake real-time pipeline snowflake databricks lakehouse infrastructure",
        "metadata": {"company_id": "NVDA", "dimension": "data_infrastructure"},
    },
    {
        "doc_id": "d4",
        "content": "CUDA GPU cluster custom silicon hardware acceleration inference",
        "metadata": {"company_id": "NVDA", "dimension": "technology_stack"},
    },
    {
        "doc_id": "d5",
        "content": "AI governance model risk management compliance framework audit trail",
        "metadata": {"company_id": "NVDA", "dimension": "ai_governance"},
    },
]

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def hybrid_retriever(tmp_path):
    """Real HybridRetriever with in-memory ChromaDB — no mocking."""
    r = HybridRetriever(persist_dir=str(tmp_path / "chroma"))
    r.index_documents(SAMPLE_DOCS)
    return r


@pytest.fixture
def mock_router():
    """
    Mock LLMRouter — returns a rich hypothesis without hitting any real API.
    The hypothesis text contains governance keywords so ChromaDB can match it.
    """
    router = MagicMock()
    router.complete = AsyncMock(return_value=MagicMock(
        choices=[MagicMock(message=MagicMock(
            content=(
                "The company maintains a formal AI governance framework with a dedicated "
                "ethics board, model explainability requirements, quarterly audits by "
                "third-party reviewers, and a responsible AI policy covering bias testing "
                "and audit trail documentation."
            )
        ))]
    ))
    return router


@pytest.fixture
def hyde_retriever(hybrid_retriever, mock_router):
    """HyDERetriever wrapping the real HybridRetriever with a mocked router."""
    return HyDERetriever(base_retriever=hybrid_retriever, router=mock_router)


# ── Helper: mock out Member A and C dependencies ─────────────────────────────
# generate_justification() calls _identify_gaps, _assess_strength,
# and orchestrate_justification — mock them so this test only focuses on HyDE.

def _patch_dependencies():
    return [
        patch(
            "app.services.justification.generate_justification._identify_gaps",
            new_callable=AsyncMock,
            return_value=["Missing: federated learning", "Missing: ISO 42001 certification"],
        ),
        patch(
            "app.services.justification.generate_justification._assess_strength",
            return_value="strong",
        ),
        patch(
            "app.services.justification.generate_justification.orchestrate_justification",
            new_callable=AsyncMock,
            side_effect=lambda justification, **kwargs: _fill_summary(justification),
        ),
    ]


async def _fill_summary(justification, score=None, level=None, level_name=None, rubric_criteria=None, **kwargs):
    """Simulate orchestrate_justification filling the summary field."""
    justification.score      = score or 84.3
    justification.level      = level or 5
    justification.level_name = level_name or "Excellent"
    justification.summary    = "NVDA demonstrates excellent AI governance."
    return justification


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestHyDEWiring:

    @pytest.mark.asyncio
    async def test_hyde_router_called_during_justification(
        self, hyde_retriever, mock_router
    ):
        """HyDE must call the LLM router to generate a hypothesis."""
        with patch("app.services.justification.generate_justification._identify_gaps",
                   new_callable=AsyncMock, return_value=[]), \
             patch("app.services.justification.generate_justification._assess_strength",
                   return_value="moderate"), \
             patch("app.services.justification.generate_justification.orchestrate_justification",
                   new_callable=AsyncMock, side_effect=_fill_summary):

            await generate_justification(
                company_id      = "NVDA",
                dimension       = "ai_governance",
                score           = 84.3,
                level           = 5,
                level_name      = "Excellent",
                rubric_criteria = "Formal AI ethics board, third-party audit, explainability",
                rubric_keywords = ["ethics", "audit", "explainability", "governance"],
                retriever       = hyde_retriever,
            )

        # Router must have been called once to generate the hypothesis
        mock_router.complete.assert_called_once()

    @pytest.mark.asyncio
    async def test_hyde_returns_relevant_docs(self, hyde_retriever, mock_router):
        """
        After hypothesis enrichment, retrieved docs should include
        ai_governance evidence (d1, d2, d5).
        """
        with patch("app.services.justification.generate_justification._identify_gaps",
                   new_callable=AsyncMock, return_value=[]), \
             patch("app.services.justification.generate_justification._assess_strength",
                   return_value="strong"), \
             patch("app.services.justification.generate_justification.orchestrate_justification",
                   new_callable=AsyncMock, side_effect=_fill_summary):

            result = await generate_justification(
                company_id      = "NVDA",
                dimension       = "ai_governance",
                score           = 84.3,
                level           = 5,
                level_name      = "Excellent",
                rubric_criteria = "Formal ethics board with audit rights",
                rubric_keywords = ["ethics", "audit", "explainability", "governance"],
                retriever       = hyde_retriever,
            )

        # Should have cited evidence from the retrieved docs
        assert len(result.cited_evidence) > 0

    @pytest.mark.asyncio
    async def test_hyde_vs_plain_retriever_evidence_count(
        self, hybrid_retriever, hyde_retriever, mock_router
    ):
        """
        HyDE should retrieve at least as many relevant docs as plain retrieval.
        The hypothesis enrichment should not reduce results.
        """
        kwargs = dict(
            company_id      = "NVDA",
            dimension       = "ai_governance",
            score           = 84.3,
            level           = 5,
            level_name      = "Excellent",
            rubric_criteria = "Formal ethics board",
            rubric_keywords = ["ethics", "audit", "governance"],
            top_k           = 5,
        )

        with patch("app.services.justification.generate_justification._identify_gaps",
                   new_callable=AsyncMock, return_value=[]), \
             patch("app.services.justification.generate_justification._assess_strength",
                   return_value="moderate"), \
             patch("app.services.justification.generate_justification.orchestrate_justification",
                   new_callable=AsyncMock, side_effect=_fill_summary):

            plain_result = await generate_justification(
                **kwargs, retriever=hybrid_retriever
            )
            hyde_result = await generate_justification(
                **kwargs, retriever=hyde_retriever
            )

        assert len(hyde_result.cited_evidence) >= len(plain_result.cited_evidence)

    @pytest.mark.asyncio
    async def test_justification_fields_populated(self, hyde_retriever, mock_router):
        """All ScoreJustification fields must be populated after the pipeline."""
        with patch("app.services.justification.generate_justification._identify_gaps",
                   new_callable=AsyncMock,
                   return_value=["Missing: ISO 42001"]), \
             patch("app.services.justification.generate_justification._assess_strength",
                   return_value="strong"), \
             patch("app.services.justification.generate_justification.orchestrate_justification",
                   new_callable=AsyncMock, side_effect=_fill_summary):

            result = await generate_justification(
                company_id      = "NVDA",
                dimension       = "ai_governance",
                score           = 84.3,
                level           = 5,
                level_name      = "Excellent",
                rubric_criteria = "Formal AI ethics board, third-party audit",
                rubric_keywords = ["ethics", "audit", "governance"],
                retriever       = hyde_retriever,
            )

        assert result.company_id        == "NVDA"
        assert result.dimension         == "ai_governance"
        assert result.score             == 84.3
        assert result.level             == 5
        assert result.level_name        == "Excellent"
        assert isinstance(result.gaps,  list)
        assert result.evidence_strength == "strong"
        assert len(result.summary)      > 0

    @pytest.mark.asyncio
    async def test_hyde_hypothesis_content_used(self, hybrid_retriever, mock_router):
        """
        Verify the hypothesis text from the mock router actually
        influences the query by checking the router was called with
        the right dimension and level context.
        """
        hyde = HyDERetriever(base_retriever=hybrid_retriever, router=mock_router)

        with patch("app.services.justification.generate_justification._identify_gaps",
                   new_callable=AsyncMock, return_value=[]), \
             patch("app.services.justification.generate_justification._assess_strength",
                   return_value="moderate"), \
             patch("app.services.justification.generate_justification.orchestrate_justification",
                   new_callable=AsyncMock, side_effect=_fill_summary):

            await generate_justification(
                company_id      = "NVDA",
                dimension       = "ai_governance",
                score           = 84.3,
                level           = 5,
                level_name      = "Excellent",
                rubric_criteria = "Formal ethics board",
                rubric_keywords = ["ethics", "audit"],
                retriever       = hyde,
            )

        # Check the prompt passed to the LLM contains dimension + level context
        call_args = mock_router.complete.call_args
        prompt_text = str(call_args)
        assert "ai_governance" in prompt_text or "Excellent" in prompt_text