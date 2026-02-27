"""
tests/cs4/test_dimension_mapper.py

Tests for Member A's contribution to Task 8.0a:
  - SIGNAL_TO_DIMENSION_WEIGHTS dict
  - get_dimension_weights()
  - get_primary_dimension()
  - get_all_dimensions_for_evidence()
  - get_weights_for_sector()
  - get_weights_for_source()  (end-to-end A + C chain)

Run:
    poetry run pytest tests/cs4/test_dimension_mapper.py -v
"""

import pytest
from decimal import Decimal
from app.models.enums import SignalCategory, Dimension
from app.services.integration.cs2_client import SourceType
from app.services.retrieval.dimension_mapper import (
    SIGNAL_TO_DIMENSION_WEIGHTS,
    SOURCE_TO_CATEGORY,
    get_dimension_weights,
    get_primary_dimension,
    get_all_dimensions_for_evidence,
    get_weights_for_sector,
    get_weights_for_source,
    get_category_for_source,
)


# ---------------------------------------------------------------------------
# Weights dict integrity
# ---------------------------------------------------------------------------

class TestWeightsDictIntegrity:
    def test_all_signal_categories_have_weights(self):
        """Every SignalCategory must exist in the weights dict."""
        # These are the categories that must have dimension weights
        required = [
            SignalCategory.TECHNOLOGY_HIRING,
            SignalCategory.INNOVATION_ACTIVITY,
            SignalCategory.DIGITAL_PRESENCE,
            SignalCategory.LEADERSHIP_SIGNALS,
            SignalCategory.CULTURE,
            SignalCategory.AI_GOVERNANCE,
            SignalCategory.USE_CASE_PORTFOLIO,
            SignalCategory.SEC_ITEM_1,
            SignalCategory.SEC_ITEM_1A,
            SignalCategory.SEC_ITEM_7,
            SignalCategory.GLASSDOOR_REVIEWS,
            SignalCategory.BOARD_COMPOSITION,
        ]
        for cat in required:
            assert cat in SIGNAL_TO_DIMENSION_WEIGHTS, \
                f"{cat.value} missing from SIGNAL_TO_DIMENSION_WEIGHTS"

    def test_all_weights_sum_to_one(self):
        """Weights within each signal category must sum to 1.0."""
        for cat, weights in SIGNAL_TO_DIMENSION_WEIGHTS.items():
            total = sum(weights.values())
            assert abs(total - 1.0) < 0.01, \
                f"{cat.value} weights sum to {total:.4f}, not 1.0"

    def test_all_individual_weights_positive(self):
        """No zero or negative weights allowed."""
        for cat, weights in SIGNAL_TO_DIMENSION_WEIGHTS.items():
            for dim, w in weights.items():
                assert w > 0, \
                    f"{cat.value}.{dim.value} has non-positive weight {w}"

    def test_weights_derived_from_shared_constants(self):
        """Weights come from SIGNAL_MAPPINGS — not duplicated hardcoded values."""
        from app.services.shared.constants import SIGNAL_MAPPINGS
        for cat, mapping in SIGNAL_MAPPINGS.items():
            if cat not in SIGNAL_TO_DIMENSION_WEIGHTS:
                continue
            weights = SIGNAL_TO_DIMENSION_WEIGHTS[cat]
            # Primary dimension weight matches
            assert abs(
                weights.get(mapping.primary_dimension, 0) -
                float(mapping.primary_weight)
            ) < 0.001


# ---------------------------------------------------------------------------
# get_dimension_weights — correct values per CS3 Task 5.0a table
# ---------------------------------------------------------------------------

class TestGetDimensionWeights:
    def test_technology_hiring_weights(self):
        w = get_dimension_weights(SignalCategory.TECHNOLOGY_HIRING)
        assert abs(w[Dimension.TALENT] - 0.70) < 0.01
        assert abs(w[Dimension.TECHNOLOGY_STACK] - 0.20) < 0.01

    def test_governance_weights(self):
        w = get_dimension_weights(SignalCategory.AI_GOVERNANCE)
        assert abs(w[Dimension.AI_GOVERNANCE] - 0.70) < 0.01

    def test_culture_signals_weights(self):
        w = get_dimension_weights(SignalCategory.CULTURE)
        assert abs(w[Dimension.CULTURE] - 0.80) < 0.01

    def test_unknown_category_fallback(self):
        """Non-existent category key returns DATA_INFRASTRUCTURE: 1.0 as default."""
        w = get_dimension_weights("nonexistent_signal_xyz")  # type: ignore
        assert w == {Dimension.DATA_INFRASTRUCTURE: 1.0}


# ---------------------------------------------------------------------------
# get_primary_dimension
# ---------------------------------------------------------------------------

class TestGetPrimaryDimension:
    def test_technology_hiring_primary_is_talent(self):
        assert get_primary_dimension(
            SignalCategory.TECHNOLOGY_HIRING
        ) == Dimension.TALENT

    def test_innovation_activity_primary_is_technology_stack(self):
        assert get_primary_dimension(
            SignalCategory.INNOVATION_ACTIVITY
        ) == Dimension.TECHNOLOGY_STACK

    def test_digital_presence_primary_is_data_infrastructure(self):
        assert get_primary_dimension(
            SignalCategory.DIGITAL_PRESENCE
        ) == Dimension.DATA_INFRASTRUCTURE

    def test_leadership_signals_primary_is_leadership(self):
        assert get_primary_dimension(
            SignalCategory.LEADERSHIP_SIGNALS
        ) == Dimension.LEADERSHIP

    def test_culture_primary_is_culture(self):
        assert get_primary_dimension(
            SignalCategory.CULTURE
        ) == Dimension.CULTURE

    def test_ai_governance_primary_is_ai_governance(self):
        assert get_primary_dimension(
            SignalCategory.AI_GOVERNANCE
        ) == Dimension.AI_GOVERNANCE


# ---------------------------------------------------------------------------
# get_all_dimensions_for_evidence
# ---------------------------------------------------------------------------

class TestGetAllDimensionsForEvidence:
    def test_default_min_weight_filters_low_weights(self):
        """min_weight=0.1 default — small weights excluded."""
        dims = get_all_dimensions_for_evidence(SignalCategory.TECHNOLOGY_HIRING)
        assert Dimension.TALENT in dims
        assert Dimension.TECHNOLOGY_STACK in dims

    def test_high_min_weight_returns_only_primary(self):
        """min_weight=0.5 should return only the primary dimension."""
        dims = get_all_dimensions_for_evidence(
            SignalCategory.TECHNOLOGY_HIRING, min_weight=0.5
        )
        assert Dimension.TALENT in dims
        assert len(dims) == 1

    def test_zero_min_weight_returns_all(self):
        dims = get_all_dimensions_for_evidence(
            SignalCategory.TECHNOLOGY_HIRING, min_weight=0.0
        )
        assert len(dims) >= 2

    def test_results_sum_leq_one(self):
        """Filtered results should still have valid weights."""
        dims = get_all_dimensions_for_evidence(
            SignalCategory.INNOVATION_ACTIVITY, min_weight=0.2
        )
        assert sum(dims.values()) <= 1.0 + 0.01


# ---------------------------------------------------------------------------
# get_weights_for_sector — reuses SECTOR_WEIGHTS from shared constants
# ---------------------------------------------------------------------------

class TestGetWeightsForSector:
    def test_technology_sector_has_7_dims(self):
        w = get_weights_for_sector("technology")
        assert len(w) == 7

    def test_financial_services_sector(self):
        w = get_weights_for_sector("financial_services")
        assert len(w) == 7

    def test_sector_normalised_spaces(self):
        """'Financial Services' should normalise to 'financial_services'."""
        w1 = get_weights_for_sector("financial_services")
        w2 = get_weights_for_sector("Financial Services")
        assert dict(w1) == dict(w2)

    def test_unknown_sector_has_fallback(self):
        """Unknown sector returns non-empty fallback."""
        w = get_weights_for_sector("unknown_xyz")
        assert len(w) > 0

    def test_sector_weights_are_decimal(self):
        w = get_weights_for_sector("technology")
        for dim, weight in w.items():
            assert isinstance(weight, Decimal)


# ---------------------------------------------------------------------------
# get_weights_for_source — end-to-end A + C chain
# ---------------------------------------------------------------------------

class TestGetWeightsForSource:
    def test_job_posting_returns_talent_primary(self):
        """JOB_POSTING → TECHNOLOGY_HIRING → TALENT is primary."""
        w = get_weights_for_source(SourceType.JOB_POSTING)
        assert Dimension.TALENT in w
        assert w[Dimension.TALENT] == get_dimension_weights(
            SignalCategory.TECHNOLOGY_HIRING
        )[Dimension.TALENT]

    def test_glassdoor_returns_culture_primary(self):
        w = get_weights_for_source(SourceType.GLASSDOOR_REVIEW)
        assert Dimension.CULTURE in w
        primary = get_primary_dimension(
            get_category_for_source(SourceType.GLASSDOOR_REVIEW)
        )
        assert primary == Dimension.CULTURE

    def test_board_proxy_returns_ai_governance_primary(self):
        w = get_weights_for_source(SourceType.BOARD_PROXY_DEF14A)
        primary = get_primary_dimension(
            get_category_for_source(SourceType.BOARD_PROXY_DEF14A)
        )
        assert primary == Dimension.AI_GOVERNANCE

    def test_unknown_source_returns_default(self):
        """UNKNOWN source falls back to DIGITAL_PRESENCE category (C's fallback)
        which maps to {DATA_INFRASTRUCTURE: 0.60, TECHNOLOGY_STACK: 0.40}."""
        w = get_weights_for_source(SourceType.UNKNOWN)
        assert Dimension.DATA_INFRASTRUCTURE in w
        assert len(w) > 0


# ---------------------------------------------------------------------------
# Confirm C's SOURCE_TO_CATEGORY is untouched
# ---------------------------------------------------------------------------

class TestMemberCUnchanged:
    def test_source_to_category_still_works(self):
        assert get_category_for_source(
            SourceType.JOB_POSTING
        ) == SignalCategory.TECHNOLOGY_HIRING

    def test_all_source_types_mapped(self):
        for st in SourceType:
            if st == SourceType.UNKNOWN:
                continue
            assert st in SOURCE_TO_CATEGORY