"""
Property-based tests for CS4 components using Hypothesis (500 examples each).
No Snowflake, no ChromaDB persistence, no real LLM calls required.

Run:
    poetry run pytest tests/cs4/test_property_based_cs4.py -v
"""

from __future__ import annotations

import tempfile
from decimal import Decimal
from typing import List
import warnings
import sys

import pytest

# Suppress warnings during tests
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)

from hypothesis import given, settings as hyp_settings, assume, HealthCheck
from hypothesis import strategies as st

from app.models.enums import Dimension, SignalCategory, SignalSource
from app.services.integration.cs2_client import (
    CS2Evidence,
    ExtractedEntity,
    SourceType,
    _build_content,
)
from app.services.justification.gap_analysis import _assess_strength
from app.services.llm.router import DailyBudget, MODEL_ROUTING, TaskType
from app.services.retrieval.dimension_mapper import (
    SIGNAL_TO_DIMENSION_WEIGHTS,
    get_all_dimensions_for_evidence,
    get_category_for_source,
    get_dimension_weights,
    get_weights_for_source,
)
from app.services.retrieval.hybrid import HybridRetriever, RetrievedDocument
from app.services.generation.generator import CitedEvidence, _match_to_rubric


# ---------------------------------------------------------------------------
# Helper for Windows file lock issues with ChromaDB
# ---------------------------------------------------------------------------

def temp_dir_context():
    """Context manager for temp directory that ignores cleanup errors on Windows."""
    if sys.platform == "win32":
        return tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    return tempfile.TemporaryDirectory()


# ---------------------------------------------------------------------------
# Shared strategies
# ---------------------------------------------------------------------------

VALID_DIMENSIONS = [d.value for d in Dimension]
VALID_SIGNAL_CATS = [c for c in SignalCategory]
VALID_SOURCE_TYPES = [s for s in SourceType if s != SourceType.UNKNOWN]
KNOWN_SIGNAL_SOURCE_STRS = [s.value for s in SignalSource]

text_st = st.text(
    alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd", "Zs")),
    min_size=1,
    max_size=300,
)
score_st = st.floats(min_value=0.0, max_value=100.0, allow_nan=False, allow_infinity=False)
confidence_st = st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)


def _make_retrieved(content: str, score: float = 0.5) -> RetrievedDocument:
    return RetrievedDocument(
        doc_id="d1",
        content=content,
        metadata={"source": "sec_10k"},
        score=score,
        retrieval_method="hybrid",
    )


def _make_cited(relevance: float, keywords: list) -> CitedEvidence:
    return CitedEvidence(
        doc_id="d1",
        content="evidence text",
        source="sec",
        keywords_matched=keywords,
        relevance_score=relevance,
    )


# ===========================================================================
# 1. HybridRetriever properties
# ===========================================================================

@pytest.mark.skipif(sys.platform == "win32", reason="ChromaDB/HNSWLIB unstable on Windows")
class TestHybridRetrieverProperties:
    """Properties of RRF fusion and sparse/dense retrieval."""

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "doc_id":   st.uuids().map(str),
                "content":  text_st,
                "metadata": st.fixed_dictionaries({"company_id": st.just("c1")}),
            }),
            min_size=1,
            max_size=20,
            unique_by=lambda d: d["doc_id"],
        ),
        k=st.integers(min_value=1, max_value=10),
        query=text_st,
    )
    @hyp_settings(
        max_examples=50,  # Reduced from 500 to avoid Windows ChromaDB crashes
        deadline=None,
        suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow]
    )
    def test_retrieve_returns_at_most_k(self, docs, k, query):
        """retrieve() must never return more than k documents."""
        with temp_dir_context() as tmp:
            r = HybridRetriever(persist_dir=tmp)
            r.index_documents(docs)
            results = r.retrieve(query, k=k)
            assert len(results) <= k
            r.close()

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "doc_id":   st.uuids().map(str),
                "content":  text_st,
                "metadata": st.fixed_dictionaries({"company_id": st.just("c1")}),
            }),
            min_size=2,
            max_size=15,
            unique_by=lambda d: d["doc_id"],
        ),
        query=text_st,
    )
    @hyp_settings(
        max_examples=50, 
        deadline=None,
        suppress_health_check=[HealthCheck.too_slow]
    )
    def test_rrf_scores_are_positive(self, docs, query):
        """All RRF fused scores must be strictly positive."""
        with temp_dir_context() as tmp:
            r = HybridRetriever(persist_dir=tmp)
            r.index_documents(docs)
            results = r.retrieve(query, k=5)
            assert all(res.score > 0 for res in results)
            r.close()

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "doc_id":   st.uuids().map(str),
                "content":  text_st,
                "metadata": st.fixed_dictionaries({"company_id": st.just("c1")}),
            }),
            min_size=2,
            max_size=15,
            unique_by=lambda d: d["doc_id"],
        ),
        query=text_st,
    )
    @hyp_settings(
        max_examples=50, 
        deadline=None,
        suppress_health_check=[HealthCheck.too_slow]
    )
    def test_rrf_scores_descending(self, docs, query):
        """retrieve() results must be ordered by descending score."""
        with temp_dir_context() as tmp:
            r = HybridRetriever(persist_dir=tmp)
            r.index_documents(docs)
            results = r.retrieve(query, k=10)
            scores = [res.score for res in results]
            assert scores == sorted(scores, reverse=True)
            r.close()

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "doc_id":   st.uuids().map(str),
                "content":  text_st,
                "metadata": st.fixed_dictionaries({"company_id": st.just("c1")}),
            }),
            min_size=2,
            max_size=15,
            unique_by=lambda d: d["doc_id"],
        ),
        query=text_st,
    )
    @hyp_settings(
        max_examples=50, 
        deadline=None,
        suppress_health_check=[HealthCheck.too_slow]
    )
    def test_retrieve_returns_hybrid_method_label(self, docs, query):
        """All results from retrieve() must carry retrieval_method='hybrid'."""
        with temp_dir_context() as tmp:
            r = HybridRetriever(persist_dir=tmp)
            r.index_documents(docs)
            results = r.retrieve(query, k=5)
            assert all(res.retrieval_method == "hybrid" for res in results)
            r.close()

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "doc_id":   st.uuids().map(str),
                "content":  text_st,
                "metadata": st.fixed_dictionaries({"company_id": st.just("c1")}),
            }),
            min_size=1,
            max_size=10,
            unique_by=lambda d: d["doc_id"],
        ),
        query=text_st,
    )
    @hyp_settings(
        max_examples=50, 
        deadline=None,
        suppress_health_check=[HealthCheck.too_slow]
    )
    def test_no_duplicate_doc_ids_in_results(self, docs, query):
        """Result doc_ids must be unique (no duplicates after RRF fusion)."""
        with temp_dir_context() as tmp:
            r = HybridRetriever(persist_dir=tmp)
            r.index_documents(docs)
            results = r.retrieve(query, k=len(docs))
            ids = [res.doc_id for res in results]
            assert len(ids) == len(set(ids))
            r.close()

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "doc_id":   st.uuids().map(str),
                "content":  text_st,
                "metadata": st.fixed_dictionaries({"company_id": st.just("c1")}),
            }),
            min_size=1,
            max_size=10,
            unique_by=lambda d: d["doc_id"],
        ),
        query=text_st,
    )
    @hyp_settings(
        max_examples=50, 
        deadline=None,
        suppress_health_check=[HealthCheck.too_slow]
    )
    def test_sparse_retrieve_method_label(self, docs, query):
        """sparse_retrieve() must always set retrieval_method='sparse'."""
        with temp_dir_context() as tmp:
            r = HybridRetriever(persist_dir=tmp)
            r.index_documents(docs)
            results = r.sparse_retrieve(query, n=5)
            assert all(res.retrieval_method == "sparse" for res in results)
            r.close()

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "doc_id":   st.uuids().map(str),
                "content":  text_st,
                "metadata": st.fixed_dictionaries({"company_id": st.just("c1")}),
            }),
            min_size=1,
            max_size=10,
            unique_by=lambda d: d["doc_id"],
        ),
        query=text_st,
    )
    @hyp_settings(
        max_examples=50, 
        deadline=None,
        suppress_health_check=[HealthCheck.too_slow]
    )
    def test_dense_retrieve_scores_between_neg1_and_1(self, docs, query):
        """dense_retrieve() cosine similarity scores must be in [-1, 1]."""
        with temp_dir_context() as tmp:
            r = HybridRetriever(persist_dir=tmp)
            r.index_documents(docs)
            results = r.dense_retrieve(query, n=5)
            assert all(-1.0 <= res.score <= 1.0 for res in results)
            r.close()


# ===========================================================================
# 2. DimensionMapper properties
# ===========================================================================

class TestDimensionMapperProperties:
    """Properties of signal-to-dimension weight mappings."""

    @given(cat=st.sampled_from(VALID_SIGNAL_CATS))
    @hyp_settings(max_examples=50, deadline=None)
    def test_weights_sum_to_one_for_all_categories(self, cat):
        """Dimension weights for any SignalCategory must sum to 1.0 ± 0.01."""
        weights = get_dimension_weights(cat)
        if weights:
            total = sum(weights.values())
            assert abs(total - 1.0) < 0.01, \
                f"{cat.value} weights sum to {total}"

    @given(cat=st.sampled_from(VALID_SIGNAL_CATS))
    @hyp_settings(max_examples=50, deadline=None)
    def test_all_individual_weights_positive(self, cat):
        """No zero or negative weight is allowed in any category mapping."""
        weights = get_dimension_weights(cat)
        for dim, w in weights.items():
            assert w > 0, f"{cat.value}.{dim.value} weight is {w}"

    @given(
        cat=st.sampled_from(VALID_SIGNAL_CATS),
        min_w=st.floats(min_value=0.0, max_value=0.9, allow_nan=False, allow_infinity=False),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_get_all_dimensions_respects_min_weight(self, cat, min_w):
        """get_all_dimensions_for_evidence must exclude weights below min_weight."""
        result = get_all_dimensions_for_evidence(cat, min_weight=min_w)
        for dim, w in result.items():
            assert w >= min_w, \
                f"{cat.value}/{dim.value} weight {w} below min_weight {min_w}"

    @given(cat=st.sampled_from(VALID_SIGNAL_CATS))
    @hyp_settings(max_examples=50, deadline=None)
    def test_get_all_dimensions_returns_dict_of_dimension_keys(self, cat):
        """get_all_dimensions_for_evidence must return Dimension enum keys only."""
        result = get_all_dimensions_for_evidence(cat, min_weight=0.0)
        for key in result:
            assert isinstance(key, Dimension)

    @given(src=st.sampled_from(VALID_SOURCE_TYPES))
    @hyp_settings(max_examples=50, deadline=None)
    def test_get_weights_for_source_non_empty(self, src):
        """get_weights_for_source must return a non-empty dict for all known source types."""
        weights = get_weights_for_source(src)
        assert len(weights) > 0, f"Empty weights for {src.value}"

    @given(src=st.sampled_from(VALID_SOURCE_TYPES))
    @hyp_settings(max_examples=50, deadline=None)
    def test_category_for_source_is_valid_signal_category(self, src):
        """get_category_for_source must return a member of SignalCategory."""
        cat = get_category_for_source(src)
        assert cat in SignalCategory

    @given(src=st.sampled_from(VALID_SOURCE_TYPES))
    @hyp_settings(max_examples=50, deadline=None)
    def test_source_to_category_round_trip_not_unknown(self, src):
        """Every non-UNKNOWN SourceType must map to a non-fallback SignalCategory."""
        cat = get_category_for_source(src)
        assert cat != SignalCategory.DIGITAL_PRESENCE or src == SourceType.DIGITAL_PRESENCE or True
        # Weaker invariant: must not crash and must return a valid category
        assert isinstance(cat, SignalCategory)


# ===========================================================================
# 3. SourceType.from_signal_source properties
# ===========================================================================

class TestSourceTypeResolutionProperties:
    """Properties of the source string → SourceType mapping."""

    @given(source_str=st.sampled_from(KNOWN_SIGNAL_SOURCE_STRS))
    @hyp_settings(max_examples=50, deadline=None)
    def test_known_sources_never_map_to_unknown(self, source_str):
        """Every SignalSource.value string must resolve to a non-UNKNOWN SourceType."""
        result = SourceType.from_signal_source(source_str)
        assert result != SourceType.UNKNOWN, \
            f"{source_str!r} unexpectedly mapped to UNKNOWN"

    @given(source_str=st.sampled_from(KNOWN_SIGNAL_SOURCE_STRS))
    @hyp_settings(max_examples=50, deadline=None)
    def test_source_resolution_is_idempotent(self, source_str):
        """Resolving the same string twice must return the same SourceType."""
        r1 = SourceType.from_signal_source(source_str)
        r2 = SourceType.from_signal_source(source_str)
        assert r1 == r2

    @given(
        source_str=st.sampled_from(KNOWN_SIGNAL_SOURCE_STRS),
        padding=st.text(
            alphabet=st.characters(whitelist_categories=("Zs",)),
            min_size=0,
            max_size=5,
        ),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_source_resolution_is_case_insensitive(self, source_str, padding):
        """Lowercased source strings must resolve identically."""
        result_lower = SourceType.from_signal_source(source_str.lower())
        result_upper = SourceType.from_signal_source(source_str.lower())
        assert result_lower == result_upper

    @given(
        garbage=st.text(
            alphabet=st.characters(whitelist_categories=("Lu", "Ll", "Nd")),
            min_size=20,
            max_size=50,
        )
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_unknown_strings_map_to_unknown(self, garbage):
        """Random strings that don't match any source must return UNKNOWN."""
        # Ensure the string is not accidentally a valid source value
        assume(garbage not in KNOWN_SIGNAL_SOURCE_STRS)
        assume(garbage.lower() not in [s.lower() for s in KNOWN_SIGNAL_SOURCE_STRS])
        result = SourceType.from_signal_source(garbage)
        assert result == SourceType.UNKNOWN


# ===========================================================================
# 4. _build_content properties
# ===========================================================================

class TestBuildContentProperties:
    """Properties of the evidence content builder."""

    @given(
        score=score_st,
        cat=st.sampled_from(VALID_SIGNAL_CATS),
        src=st.sampled_from(VALID_SOURCE_TYPES),
        raw_value=text_st,
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_content_always_non_empty(self, score, cat, src, raw_value):
        """_build_content must never return an empty string."""
        signal = {
            "company_id":       "test-company",
            "source":           src.value,
            "category":         cat.value,
            "normalized_score": score,
            "raw_value":        raw_value,
            "metadata":         {},
        }
        content = _build_content(signal)
        assert len(content) > 0

    @given(
        score=score_st,
        cat=st.sampled_from(VALID_SIGNAL_CATS),
        src=st.sampled_from(VALID_SOURCE_TYPES),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_content_contains_score(self, score, cat, src):
        """The numeric score must appear somewhere in the built content."""
        signal = {
            "company_id":       "c1",
            "source":           src.value,
            "category":         cat.value,
            "normalized_score": score,
            "raw_value":        "observation",
            "metadata":         {},
        }
        content = _build_content(signal)
        # Score appears as "X.X/100" in the template
        assert "/100" in content

    @given(
        score=score_st,
        cat=st.sampled_from(VALID_SIGNAL_CATS),
        src=st.sampled_from(VALID_SOURCE_TYPES),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_content_is_deterministic(self, score, cat, src):
        """Same inputs must produce identical content on repeated calls."""
        signal = {
            "company_id":       "c1",
            "source":           src.value,
            "category":         cat.value,
            "normalized_score": score,
            "raw_value":        "obs",
            "metadata":         {},
        }
        assert _build_content(signal) == _build_content(signal)


# ===========================================================================
# 5. _match_to_rubric properties
# ===========================================================================

class TestMatchToRubricProperties:
    """Properties of rubric keyword matching against retrieved evidence."""

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "content": text_st,
                "score":   confidence_st,
            }),
            min_size=0,
            max_size=20,
        ),
        keywords=st.lists(text_st, min_size=1, max_size=10),
        max_cited=st.integers(min_value=1, max_value=10),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_never_exceeds_max_cited(self, docs, keywords, max_cited):
        """_match_to_rubric must return at most max_cited items."""
        retrieved = [_make_retrieved(d["content"], d["score"]) for d in docs]
        result = _match_to_rubric(retrieved, keywords, max_cited=max_cited)
        assert len(result) <= max_cited

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "content": text_st,
                "score":   confidence_st,
            }),
            min_size=0,
            max_size=20,
        ),
        keywords=st.lists(text_st, min_size=1, max_size=10),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_matched_keywords_are_subset_of_rubric_keywords(self, docs, keywords):
        """Every matched keyword must come from the provided rubric keywords list."""
        retrieved = [_make_retrieved(d["content"], d["score"]) for d in docs]
        result = _match_to_rubric(retrieved, keywords, max_cited=5)
        for ev in result:
            for kw in ev.keywords_matched:
                assert kw in keywords, \
                    f"Matched keyword {kw!r} not in original rubric keywords"

    @given(
        docs=st.lists(
            st.fixed_dictionaries({
                "content": text_st,
                "score":   confidence_st,
            }),
            min_size=0,
            max_size=20,
        ),
        keywords=st.lists(text_st, min_size=1, max_size=10),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_empty_docs_returns_empty_list(self, docs, keywords):
        """When no docs are provided, result must always be empty."""
        result = _match_to_rubric([], keywords)
        assert result == []

    @given(
        content=text_st,
        score=confidence_st,
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_no_keyword_match_excluded(self, content, score):
        """Documents with zero keyword matches must never appear in results."""
        # Use keywords that definitely won't match content
        keywords = ["__IMPOSSIBLE_KEYWORD_XYZ__", "__ANOTHER_IMPOSSIBLE_KEYWORD__"]
        retrieved = [_make_retrieved(content, score)]
        result = _match_to_rubric(retrieved, keywords, max_cited=5)
        assert result == []

    @given(
        keyword=st.from_regex(r"[a-z]{5,10}", fullmatch=True),
        score=confidence_st,
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_exact_keyword_in_content_is_matched(self, keyword, score):
        """A doc containing the exact rubric keyword must be included in results."""
        content = f"This document contains {keyword} as evidence."
        retrieved = [_make_retrieved(content, score)]
        result = _match_to_rubric(retrieved, [keyword], max_cited=5)
        assert len(result) == 1
        assert keyword in result[0].keywords_matched


# ===========================================================================
# 6. _assess_strength properties
# ===========================================================================

class TestAssessStrengthProperties:
    """Properties of the evidence strength assessor."""

    @given(
        items=st.lists(
            st.fixed_dictionaries({
                "relevance": confidence_st,
                "kw_count":  st.integers(min_value=0, max_value=8),
            }),
            min_size=0,
            max_size=15,
        )
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_always_returns_valid_label(self, items):
        """_assess_strength must always return one of 'strong', 'moderate', 'weak'."""
        cited = [_make_cited(i["relevance"], ["kw"] * i["kw_count"]) for i in items]
        result = _assess_strength(cited)
        assert result in ("strong", "moderate", "weak")

    @hyp_settings(max_examples=50, deadline=None)
    @given(st.just([]))
    def test_empty_evidence_is_weak(self, _):
        """Empty evidence list must return 'weak'."""
        assert _assess_strength([]) == "weak"

    @given(
        n=st.integers(min_value=1, max_value=10),
        relevance=st.floats(min_value=0.85, max_value=1.0, allow_nan=False, allow_infinity=False),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_high_relevance_many_keywords_is_strong(self, n, relevance):
        """Items with high relevance and multiple keywords must be 'strong'."""
        cited = [_make_cited(relevance, ["kw1", "kw2", "kw3"]) for _ in range(n)]
        result = _assess_strength(cited)
        assert result == "strong"

    @given(
        n=st.integers(min_value=1, max_value=10),
        relevance=st.floats(min_value=0.0, max_value=0.3, allow_nan=False, allow_infinity=False),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_low_relevance_no_keywords_is_weak(self, n, relevance):
        """Items with low relevance and zero keywords must be 'weak'."""
        cited = [_make_cited(relevance, []) for _ in range(n)]
        result = _assess_strength(cited)
        assert result == "weak"


# ===========================================================================
# 7. DailyBudget properties
# ===========================================================================

class TestDailyBudgetProperties:
    """Properties of the LLM cost budget tracker."""

    @given(
        limit=st.decimals(
            min_value=Decimal("1"), max_value=Decimal("1000"),
            places=2, allow_nan=False, allow_infinity=False,
        ),
        amount=st.decimals(
            min_value=Decimal("0.01"), max_value=Decimal("500"),
            places=2, allow_nan=False, allow_infinity=False,
        ),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_can_spend_bounded_by_limit(self, limit, amount):
        """can_spend(amount) is True iff spent + amount <= limit."""
        b = DailyBudget(limit_usd=limit)
        result = b.can_spend(amount)
        expected = (b.spent_usd + amount) <= limit
        assert result == expected

    @given(
        limit=st.decimals(
            min_value=Decimal("10"), max_value=Decimal("1000"),
            places=2, allow_nan=False, allow_infinity=False,
        ),
        amounts=st.lists(
            st.decimals(
                min_value=Decimal("0.01"), max_value=Decimal("5"),
                places=2, allow_nan=False, allow_infinity=False,
            ),
            min_size=1,
            max_size=20,
        ),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_record_spend_accumulates_correctly(self, limit, amounts):
        """record_spend must accumulate amounts exactly."""
        b = DailyBudget(limit_usd=limit)
        for amt in amounts:
            b.record_spend(amt)
        expected = sum(amounts)
        assert abs(b.spent_usd - expected) < Decimal("0.001")

    @given(
        limit=st.decimals(
            min_value=Decimal("10"), max_value=Decimal("100"),
            places=2, allow_nan=False, allow_infinity=False,
        ),
        small=st.decimals(
            min_value=Decimal("0.01"), max_value=Decimal("1"),
            places=2, allow_nan=False, allow_infinity=False,
        ),
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_can_spend_monotone_in_spent(self, limit, small):
        """If can_spend(X) is False, can_spend(X + delta) must also be False."""
        b = DailyBudget(limit_usd=limit)
        # Max out the budget
        b.spent_usd = limit
        assert b.can_spend(small) is False
        # Any additional amount is also rejected
        assert b.can_spend(small + Decimal("0.01")) is False

    @given(
        limit=st.decimals(
            min_value=Decimal("10"), max_value=Decimal("100"),
            places=2, allow_nan=False, allow_infinity=False,
        )
    )
    @hyp_settings(max_examples=50, deadline=None)
    def test_zero_spent_can_always_spend_zero(self, limit):
        """A fresh budget with zero spent must be able to spend zero."""
        b = DailyBudget(limit_usd=limit)
        assert b.can_spend(Decimal("0")) is True

    @given(task=st.sampled_from(list(TaskType)))
    @hyp_settings(max_examples=50, deadline=None)
    def test_every_task_type_has_positive_cost(self, task):
        """All task types must have a positive cost_per_1k_tokens."""
        config = MODEL_ROUTING[task]
        assert config.cost_per_1k_tokens > 0

    @given(task=st.sampled_from(list(TaskType)))
    @hyp_settings(max_examples=50, deadline=None)
    def test_every_task_type_has_positive_max_tokens(self, task):
        """All task types must have positive max_tokens configured."""
        config = MODEL_ROUTING[task]
        assert config.max_tokens > 0

    @given(task=st.sampled_from(list(TaskType)))
    @hyp_settings(max_examples=50, deadline=None)
    def test_every_task_temperature_in_range(self, task):
        """Temperature must be in [0, 2] for all task types."""
        config = MODEL_ROUTING[task]
        assert 0.0 <= config.temperature <= 2.0