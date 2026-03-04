"""
app/models/scoring.py
---------------------
Pure data-classes used by the scoring layer.

Kept separate from enums.py so that both:
  - app/scoring/evidence_mapper.py
  - app/services/shared/constants.py
can import DimensionMapping without creating a circular dependency.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from app.models.enums import Dimension, SignalCategory, ScoreLevel
from enum import Enum
from dataclasses import dataclass


@dataclass
class DimensionMapping:
    """
    Defines how a SignalCategory contributes to Dimensions.

    Each source has:
    - ONE primary dimension  (highest weight)
    - Multiple secondary dimensions (supporting contributions)
    """
    source: SignalCategory
    primary_dimension: Dimension
    primary_weight: Decimal
    secondary_mappings: Dict[Dimension, Decimal] = field(default_factory=dict)
    reliability: Decimal = Decimal("0.85")


@dataclass
class EvidenceScore:
    """A single signal score with metadata."""
    source: SignalCategory
    score: Decimal        # 0-100
    confidence: Decimal   # 0-1
    raw_value: str = ""
    metadata: Dict = field(default_factory=dict)


@dataclass
class SignalContribution:
    """Documents how one signal contributed to a dimension."""
    source: SignalCategory
    weight: Decimal
    signal_score: Decimal
    weighted_contribution: Decimal
    is_primary: bool


@dataclass
class DimensionScore:
    """Final dimension score with full audit trail."""
    dimension: Dimension
    score: Decimal        # 0-100
    confidence: Decimal   # 0-1
    contributions: List[SignalContribution]
    total_weight: Decimal
    method: str           # "weighted_average" | "default"
    # CS4 fields — optional so CS3 scoring engine is unaffected
    level: Optional[ScoreLevel] = None
    confidence_interval: Optional[Tuple[float, float]] = None
    evidence_count: int = 0
    last_updated: str = ""

    def get_explanation(self) -> str:
        if self.method == "default":
            return f"{self.dimension.value}: No signal data → default score 50.0"
        parts = [f"{self.dimension.value} = "]
        for contrib in self.contributions:
            marker = " [PRIMARY]" if contrib.is_primary else ""
            parts.append(
                f"{contrib.source.value}({contrib.signal_score:.1f}) × "
                f"{contrib.weight:.2f}{marker} = {contrib.weighted_contribution:.1f}"
            )
        parts.append(f"→ TOTAL: {self.score:.1f}/100")
        return " + ".join(parts)

class ScoreLevel(Enum):
    LEVEL_5 = (80, 100, "Excellent")
    LEVEL_4 = (60, 79,  "Good")
    LEVEL_3 = (40, 59,  "Adequate")
    LEVEL_2 = (20, 39,  "Developing")
    LEVEL_1 = (0,  19,  "Nascent")

    @property
    def min_score(self) -> int:
        return self.value[0]

    @property
    def max_score(self) -> int:
        return self.value[1]

    @property
    def label(self) -> str:
        return self.value[2]


@dataclass
class RubricCriteria:
    level: ScoreLevel
    keywords: List[str]
    min_keyword_matches: int
    quantitative_threshold: float