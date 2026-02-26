from __future__ import annotations

from typing import Dict

from app.models.enums import SignalCategory
from app.services.integration.cs2_client import SourceType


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