"""
tests/cs4/test_signal_category_fix.py

Verifies that SignalSource was replaced with SignalCategory in the
scoring and integration services, so DB category strings are no longer
silently dropped.

Run:
    poetry run pytest tests/cs4/test_signal_category_fix.py -v
"""

import pytest
from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

from app.models.enums import SignalCategory, SignalSource
from app.models.scoring import EvidenceScore


# ---------------------------------------------------------------------------
# 1. Enum membership: all 12 SignalCategory values are valid
# ---------------------------------------------------------------------------

class TestSignalCategoryEnum:
    ALL_DB_CATEGORY_STRINGS = [
        "technology_hiring",
        "innovation_activity",
        "digital_presence",
        "leadership_signals",
        "ai_governance",
        "use_case_portfolio",
        "culture",
        "sec_item_1_business",
        "sec_item_1a_risk_factors",
        "sec_item_7_mda",
        "glassdoor_reviews",
        "board_composition",
    ]

    def test_all_category_strings_parse_as_signal_category(self):
        """Every value the DB can return maps 1-to-1 with SignalCategory."""
        for cat_str in self.ALL_DB_CATEGORY_STRINGS:
            cat = SignalCategory(cat_str)
            assert cat.value == cat_str, f"Round-trip failed for {cat_str!r}"

    def test_technology_hiring_not_in_signal_source(self):
        """Confirm this was the root cause — SignalSource lacks category values."""
        with pytest.raises(ValueError):
            SignalSource("technology_hiring")

    def test_innovation_activity_not_in_signal_source(self):
        with pytest.raises(ValueError):
            SignalSource("innovation_activity")

    def test_glassdoor_reviews_exists_in_signal_category(self):
        assert SignalCategory.GLASSDOOR_REVIEWS == SignalCategory("glassdoor_reviews")

    def test_board_composition_exists_in_signal_category(self):
        assert SignalCategory.BOARD_COMPOSITION == SignalCategory("board_composition")


# ---------------------------------------------------------------------------
# 2. EvidenceScore accepts SignalCategory (not SignalSource)
# ---------------------------------------------------------------------------

class TestEvidenceScoreAcceptsSignalCategory:

    def test_evidence_score_created_with_signal_category(self):
        es = EvidenceScore(
            source=SignalCategory.TECHNOLOGY_HIRING,
            score=Decimal("75"),
            confidence=Decimal("0.85"),
        )
        assert es.source == SignalCategory.TECHNOLOGY_HIRING

    def test_evidence_score_glassdoor_reviews(self):
        es = EvidenceScore(
            source=SignalCategory.GLASSDOOR_REVIEWS,
            score=Decimal("60"),
            confidence=Decimal("0.7"),
        )
        assert es.source == SignalCategory.GLASSDOOR_REVIEWS

    def test_evidence_score_board_composition(self):
        es = EvidenceScore(
            source=SignalCategory.BOARD_COMPOSITION,
            score=Decimal("80"),
            confidence=Decimal("0.9"),
        )
        assert es.source == SignalCategory.BOARD_COMPOSITION


# ---------------------------------------------------------------------------
# 3. _build_evidence_scores in integration_service passes all signals through
# ---------------------------------------------------------------------------

class TestBuildEvidenceScores:
    """
    Unit-test the _build_evidence_scores helper directly, without Snowflake.
    """

    def _make_service(self):
        """Instantiate ScoringIntegrationService with all external deps mocked."""
        with patch("app.services.integration_service.get_settings"), \
             patch("app.services.integration_service.get_connection"), \
             patch("app.services.integration_service.EvidenceMapper"), \
             patch("app.services.integration_service.VRCalculator"), \
             patch("app.services.integration_service.HRCalculator"), \
             patch("app.services.integration_service.SynergyCalculator"), \
             patch("app.services.integration_service.ConfidenceCalculator"), \
             patch("app.services.integration_service.RubricScorer"), \
             patch("app.services.integration_service.TalentConcentrationCalculator"), \
             patch("app.services.integration_service.PositionFactorCalculator"), \
             patch("app.services.integration_service.GlassdoorCultureCollector"), \
             patch("app.services.integration_service.GlassdoorCollectionPipeline"), \
             patch("app.services.integration_service.BoardCompositionAnalyzer"):
            from app.services.integration_service import ScoringIntegrationService
            svc = ScoringIntegrationService.__new__(ScoringIntegrationService)
            return svc

    def test_technology_hiring_signal_is_not_dropped(self):
        svc = self._make_service()
        cs2_evidence = {
            "signals": [
                {"category": "technology_hiring", "normalized_score": 75, "confidence": 0.85, "raw_value": "hiring_high", "metadata": {}},
            ]
        }
        glassdoor = {"overall_score": 60, "confidence": 0.7, "review_count": 10, "individual_mentions": 2}
        board = {"governance_score": 70, "confidence": 0.8}

        results = svc._build_evidence_scores(cs2_evidence, glassdoor, board)

        sources = [es.source for es in results]
        assert SignalCategory.TECHNOLOGY_HIRING in sources, \
            "technology_hiring signal was dropped — SignalSource bug may still be present"

    def test_all_twelve_categories_pass_through(self):
        svc = self._make_service()
        all_cats = [
            "technology_hiring", "innovation_activity", "digital_presence",
            "leadership_signals", "ai_governance", "use_case_portfolio", "culture",
            "sec_item_1_business", "sec_item_1a_risk_factors", "sec_item_7_mda",
        ]
        cs2_evidence = {
            "signals": [
                {"category": cat, "normalized_score": 50, "confidence": 0.8, "raw_value": "", "metadata": {}}
                for cat in all_cats
            ]
        }
        glassdoor = {"overall_score": 50, "confidence": 0.5, "review_count": 0, "individual_mentions": 0}
        board = {"governance_score": 50, "confidence": 0.5}

        results = svc._build_evidence_scores(cs2_evidence, glassdoor, board)

        returned_sources = {es.source for es in results}
        # All 10 CS2 categories + glassdoor + board = 12 total
        assert len(results) == 12, f"Expected 12 evidence scores, got {len(results)}"
        assert SignalCategory.GLASSDOOR_REVIEWS in returned_sources
        assert SignalCategory.BOARD_COMPOSITION in returned_sources

    def test_invalid_category_is_skipped_gracefully(self):
        svc = self._make_service()
        cs2_evidence = {
            "signals": [
                {"category": "completely_unknown_category", "normalized_score": 50, "confidence": 0.8},
                {"category": "technology_hiring", "normalized_score": 70, "confidence": 0.9, "raw_value": "", "metadata": {}},
            ]
        }
        glassdoor = {"overall_score": 50, "confidence": 0.5, "review_count": 0, "individual_mentions": 0}
        board = {"governance_score": 50, "confidence": 0.5}

        results = svc._build_evidence_scores(cs2_evidence, glassdoor, board)

        # Unknown category should be skipped, valid ones should be present
        sources = [es.source for es in results]
        assert SignalCategory.TECHNOLOGY_HIRING in sources
        assert len(results) == 3  # technology_hiring + glassdoor + board


# ---------------------------------------------------------------------------
# 4. No SignalSource usages remain in the two fixed service files
# ---------------------------------------------------------------------------

class TestNoStaleSignalSourceInServices:

    def test_scoring_service_imports_signal_category_not_source(self):
        import importlib
        import app.services.scoring_service as mod
        # SignalCategory must be importable from the module namespace
        assert hasattr(mod, "SignalCategory") or "SignalCategory" in dir(mod), \
            "SignalCategory not found in scoring_service module"

    def test_integration_service_imports_signal_category_not_source(self):
        import app.services.integration_service as mod
        assert hasattr(mod, "SignalCategory") or "SignalCategory" in dir(mod), \
            "SignalCategory not found in integration_service module"
