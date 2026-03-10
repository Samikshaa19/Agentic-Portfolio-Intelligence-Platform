"""
app/services/workflows/ic_strengths_risks.py
Member A — IC Workflow: Strengths & Risks

Two functions called by C's ICPrepWorkflow.prepare_meeting():
    _identify_strengths() → top 3 dimensions where company is strong
    _assess_risks()       → execution risks for the IC to be aware of
"""

from __future__ import annotations

from typing import List, Dict, TYPE_CHECKING
import structlog

if TYPE_CHECKING:
    from app.services.integration.cs3_client import CompanyAssessment
    from app.services.generation.generator import ScoreJustification
    from app.models.enums import Dimension

logger = structlog.get_logger()


def _identify_strengths(
    assessment: "CompanyAssessment",
    justifications: "Dict[Dimension, ScoreJustification]",
) -> List[str]:
    """
    Identify top 3 dimensions where the company is performing strongly.

    A dimension counts as a strength if:
      - Score level is 4 or 5 (Good or Excellent)
      - Evidence strength is "strong" or "moderate" (not weak/unsupported)

    Returns up to 3 strings sorted by level descending, e.g.:
      "Data Infrastructure: Level 5 (Excellent) - 4 evidence items"
    """
    # Collect strengths with their level for sorting
    strength_items = []

    for dim, j in justifications.items():
        if j.level >= 4 and j.evidence_strength in ["strong", "moderate"]:
            evidence_count = len(j.cited_evidence) if hasattr(j, "cited_evidence") else 0
            # Handle both enum and int types for level
            level_int = int(j.level) if hasattr(j.level, 'value') else j.level
            level_name = j.level.name_label if hasattr(j.level, 'name_label') else j.level_name
            strength_str = (
                f"{dim.replace('_', ' ').title()}: Level {level_int} ({level_name})"
                f" - {evidence_count} evidence items"
            )
            strength_items.append((level_int, strength_str))

    # Sort by level descending — Level 5 before Level 4
    strength_items.sort(key=lambda x: -x[0])
    strengths = [item[1] for item in strength_items]

    logger.info("strengths_identified", count=len(strengths[:3]))
    return strengths[:3]


def _assess_risks(
    assessment: "CompanyAssessment",
    justifications: "Dict[Dimension, ScoreJustification]",
) -> List[str]:
    """
    Identify execution risks for the IC to be aware of.

    Three risk signals checked:
      1. High talent concentration  → key person / retention risk
      2. Dimensions with weak evidence → scores may not be reliable
      3. Negative position factor   → below-average vs sector peers

    Returns up to 5 risk strings.
    """
    risks = []

    # Risk 1 — talent concentration above 25% is a red flag
    if assessment.talent_concentration > 0.25:
        risks.append(
            f"High talent concentration ({assessment.talent_concentration:.2f})"
            f" - key person risk"
        )

    # Risk 2 — dimensions where evidence is weak
    weak_dims = [
        dim for dim, j in justifications.items()
        if j.evidence_strength == "weak"
    ]
    if weak_dims:
        dim_names = ", ".join(d.replace("_", " ") for d in weak_dims)
        risks.append(f"Weak evidence for: {dim_names}")

    # Risk 3 — negative position factor means below sector average
    if assessment.position_factor < 0:
        risks.append(
            f"Below-average sector position"
            f" (factor={assessment.position_factor:+.2f})"
        )

    logger.info("risks_assessed", count=len(risks[:5]))
    return risks[:5]