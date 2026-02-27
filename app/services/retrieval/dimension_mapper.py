"""
app/services/retrieval/dimension_mapper.py
==========================================
Task 8.0a: Evidence-to-Dimension Mapper [INTEGRATION]

Member C (Source mapping) — already written:
    SOURCE_TO_CATEGORY: SourceType → SignalCategory
    get_category_for_source()

Member A (Weights dict) — added here:
    SIGNAL_TO_DIMENSION_WEIGHTS: SignalCategory → {Dimension: float}
    get_dimension_weights()
    get_primary_dimension()
    get_all_dimensions_for_evidence()
    get_weights_for_sector()

Together these two parts form the complete dimension mapper:
    physical source  →  signal category  →  dimension weights
    (C's part)           (joins here)        (A's part)
"""

from __future__ import annotations

from typing import Dict, List, Optional
from decimal import Decimal

from app.models.enums import SignalCategory, Dimension
from app.services.integration.cs2_client import SourceType
from app.services.shared.constants import SIGNAL_MAPPINGS, SECTOR_WEIGHTS


# ===========================================================================
# MEMBER C — Source mapping (SourceType → SignalCategory)
# ===========================================================================

SOURCE_TO_CATEGORY: Dict[SourceType, SignalCategory] = {
    SourceType.JOB_POSTING:        SignalCategory.TECHNOLOGY_HIRING,
    SourceType.PATENT_USPTO:       SignalCategory.INNOVATION_ACTIVITY,
    SourceType.DIGITAL_PRESENCE:   SignalCategory.DIGITAL_PRESENCE,
    SourceType.SEC_10K_ITEM_1:     SignalCategory.USE_CASE_PORTFOLIO,
    SourceType.SEC_10K_ITEM_1A:    SignalCategory.AI_GOVERNANCE,
    SourceType.SEC_10K_ITEM_7:     SignalCategory.LEADERSHIP_SIGNALS,
    SourceType.GLASSDOOR_REVIEW:   SignalCategory.CULTURE,
    SourceType.BOARD_PROXY_DEF14A: SignalCategory.AI_GOVERNANCE,
    SourceType.LEADERSHIP:         SignalCategory.LEADERSHIP_SIGNALS,
    SourceType.AI_GOVERNANCE:      SignalCategory.AI_GOVERNANCE,
    SourceType.USE_CASE_PORTFOLIO: SignalCategory.USE_CASE_PORTFOLIO,
}


def get_category_for_source(source_type: SourceType) -> SignalCategory:
    """
    Return the SignalCategory for a given SourceType.
    Falls back to DIGITAL_PRESENCE for unknown sources.
    """
    return SOURCE_TO_CATEGORY.get(source_type, SignalCategory.DIGITAL_PRESENCE)


# ===========================================================================
# MEMBER A — Weights dict (SignalCategory → {Dimension: weight})
#
# Built from SIGNAL_MAPPINGS in app/services/shared/constants.py
# which mirrors CS3 Task 5.0a Signal-to-Dimension Mapping Matrix.
#
# Rather than duplicating the weights, we derive them from the
# shared constants so there is ONE source of truth.
# ===========================================================================

def _build_weights_dict() -> Dict[SignalCategory, Dict[Dimension, float]]:
    """
    Build SIGNAL_TO_DIMENSION_WEIGHTS from two sources:

    1. SIGNAL_MAPPINGS (constants.py) — team's shared constants
       Contains: SEC_ITEM_1, SEC_ITEM_1A, SEC_ITEM_7, GLASSDOOR_REVIEWS,
                 BOARD_COMPOSITION, AI_GOVERNANCE, USE_CASE_PORTFOLIO

    2. CS3 Task 5.0a table — hardcoded here for signal categories not
       covered by SIGNAL_MAPPINGS (TECHNOLOGY_HIRING, INNOVATION_ACTIVITY,
       DIGITAL_PRESENCE, LEADERSHIP_SIGNALS, CULTURE)
    """
    # Start with what's in shared constants
    weights: Dict[SignalCategory, Dict[Dimension, float]] = {}
    for signal_category, mapping in SIGNAL_MAPPINGS.items():
        dim_weights: Dict[Dimension, float] = {
            mapping.primary_dimension: float(mapping.primary_weight)
        }
        for dim, w in mapping.secondary_mappings.items():
            dim_weights[dim] = float(w)
        weights[signal_category] = dim_weights

    # Fill in signal categories not in SIGNAL_MAPPINGS
    # Source: CS3 Task 5.0a Signal-to-Dimension Mapping Matrix
    _missing: Dict[SignalCategory, Dict[Dimension, float]] = {
        SignalCategory.TECHNOLOGY_HIRING: {
            Dimension.TALENT:           0.70,
            Dimension.TECHNOLOGY_STACK: 0.20,
            Dimension.CULTURE:          0.10,
        },
        SignalCategory.INNOVATION_ACTIVITY: {
            Dimension.TECHNOLOGY_STACK:    0.50,
            Dimension.USE_CASE_PORTFOLIO:  0.30,
            Dimension.DATA_INFRASTRUCTURE: 0.20,
        },
        SignalCategory.DIGITAL_PRESENCE: {
            Dimension.DATA_INFRASTRUCTURE: 0.60,
            Dimension.TECHNOLOGY_STACK:    0.40,
        },
        SignalCategory.LEADERSHIP_SIGNALS: {
            Dimension.LEADERSHIP:    0.60,
            Dimension.AI_GOVERNANCE: 0.25,
            Dimension.CULTURE:       0.15,
        },
        SignalCategory.CULTURE: {
            Dimension.CULTURE:    0.80,
            Dimension.TALENT:     0.10,
            Dimension.LEADERSHIP: 0.10,
        },
    }

    # Only add if not already covered by SIGNAL_MAPPINGS
    for cat, w in _missing.items():
        if cat not in weights:
            weights[cat] = w

    return weights


# The weights dict — Member A's core contribution
# {SignalCategory → {Dimension → weight}}  weights sum to 1.0 per category
SIGNAL_TO_DIMENSION_WEIGHTS: Dict[SignalCategory, Dict[Dimension, float]] = (
    _build_weights_dict()
)


def get_dimension_weights(
    signal_category: SignalCategory,
) -> Dict[Dimension, float]:
    """
    Returns the dimension weight dict for a signal category.

    e.g. TECHNOLOGY_HIRING →
        {TALENT: 0.70, TECHNOLOGY_STACK: 0.20, CULTURE: 0.10}

    Falls back to {DATA_INFRASTRUCTURE: 1.0} for unknown categories.
    """
    return SIGNAL_TO_DIMENSION_WEIGHTS.get(
        signal_category,
        {Dimension.DATA_INFRASTRUCTURE: 1.0}
    )


def get_primary_dimension(signal_category: SignalCategory) -> Dimension:
    """
    Returns the dimension with the highest weight for a signal category.

    e.g. TECHNOLOGY_HIRING → TALENT (0.70 is highest)
    """
    weights = get_dimension_weights(signal_category)
    return max(weights.items(), key=lambda x: x[1])[0]


def get_all_dimensions_for_evidence(
    signal_category: SignalCategory,
    min_weight: float = 0.1,
) -> Dict[Dimension, float]:
    """
    Returns only dimensions with weight >= min_weight.

    Used by the RAG indexer to decide which dimension namespaces
    to index a piece of evidence into.

    e.g. INNOVATION_ACTIVITY with min_weight=0.2 →
        {TECHNOLOGY_STACK: 0.50, USE_CASE_PORTFOLIO: 0.30,
         DATA_INFRASTRUCTURE: 0.20}
    """
    weights = get_dimension_weights(signal_category)
    return {d: w for d, w in weights.items() if w >= min_weight}


def get_weights_for_sector(sector: str) -> Dict[str, Decimal]:
    """
    Returns the sector-specific V^R dimension weights from SECTOR_WEIGHTS.

    Used by the LiteLLM router (Member B) when routing scoring jobs —
    different sectors weight dimensions differently.

    e.g. get_weights_for_sector("technology") →
        {"data_infrastructure": 0.25, "talent_skills": 0.20, ...}

    Falls back to "business_services" weights for unknown sectors.
    """
    key = sector.lower().strip().replace(" ", "_").replace("-", "_")
    return SECTOR_WEIGHTS.get(key, SECTOR_WEIGHTS.get("business_services", {}))


def get_weights_for_source(source_type: SourceType) -> Dict[Dimension, float]:
    """
    End-to-end convenience: SourceType → dimension weights directly.

    Chains C's source mapping with A's weights dict:
        SourceType → SignalCategory → {Dimension: weight}

    e.g. SourceType.JOB_POSTING →
        {TALENT: 0.70, TECHNOLOGY_STACK: 0.20, CULTURE: 0.10}
    """
    category = get_category_for_source(source_type)
    return get_dimension_weights(category)