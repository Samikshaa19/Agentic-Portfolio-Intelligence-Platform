"""
tests/cs4/test_ic_strengths_risks.py

Run:
    poetry run pytest tests/cs4/test_ic_strengths_risks.py -v
"""

import pytest
from dataclasses import dataclass, field
from typing import List


# ── Stubs (avoid heavy imports) ───────────────────────────────────────────────

@dataclass
class MockAssessment:
    talent_concentration: float
    position_factor: float
    org_air_score: float = 70.0


@dataclass
class MockJustification:
    level: int
    level_name: str
    evidence_strength: str
    cited_evidence: list = field(default_factory=list)
    gaps: list = field(default_factory=list)


from app.services.workflows.ic_strengths_risks import _identify_strengths, _assess_risks


# ─────────────────────────────────────────────
# _identify_strengths tests
# ─────────────────────────────────────────────

class TestIdentifyStrengths:

    def test_returns_level_4_strong_evidence(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=0.1)
        justifications = {
            "data_infrastructure": MockJustification(level=4, level_name="Good", evidence_strength="strong"),
        }
        result = _identify_strengths(assessment, justifications)
        assert len(result) == 1
        assert "Data Infrastructure" in result[0]
        assert "Level 4" in result[0]

    def test_excludes_weak_evidence(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=0.1)
        justifications = {
            "data_infrastructure": MockJustification(level=4, level_name="Good", evidence_strength="weak"),
        }
        result = _identify_strengths(assessment, justifications)
        assert result == []

    def test_excludes_low_levels(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=0.1)
        justifications = {
            "talent": MockJustification(level=3, level_name="Adequate", evidence_strength="strong"),
        }
        result = _identify_strengths(assessment, justifications)
        assert result == []

    def test_capped_at_three(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=0.1)
        justifications = {
            "data_infrastructure": MockJustification(level=5, level_name="Excellent", evidence_strength="strong"),
            "ai_governance":       MockJustification(level=4, level_name="Good",      evidence_strength="strong"),
            "technology_stack":    MockJustification(level=4, level_name="Good",      evidence_strength="moderate"),
            "talent":              MockJustification(level=4, level_name="Good",      evidence_strength="strong"),
        }
        result = _identify_strengths(assessment, justifications)
        assert len(result) <= 3

    def test_sorted_by_level_descending(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=0.1)
        justifications = {
            "ai_governance":    MockJustification(level=4, level_name="Good",      evidence_strength="strong"),
            "data_infrastructure": MockJustification(level=5, level_name="Excellent", evidence_strength="strong"),
        }
        result = _identify_strengths(assessment, justifications)
        assert "Level 5" in result[0]

    def test_empty_justifications(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=0.1)
        result = _identify_strengths(assessment, {})
        assert result == []


# ─────────────────────────────────────────────
# _assess_risks tests
# ─────────────────────────────────────────────

class TestAssessRisks:

    def test_high_talent_concentration_flagged(self):
        assessment = MockAssessment(talent_concentration=0.30, position_factor=0.1)
        result = _assess_risks(assessment, {})
        assert any("talent concentration" in r for r in result)

    def test_low_talent_concentration_not_flagged(self):
        assessment = MockAssessment(talent_concentration=0.10, position_factor=0.1)
        result = _assess_risks(assessment, {})
        assert not any("talent concentration" in r for r in result)

    def test_weak_evidence_dimensions_flagged(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=0.1)
        justifications = {
            "ai_governance": MockJustification(level=3, level_name="Adequate", evidence_strength="weak"),
        }
        result = _assess_risks(assessment, justifications)
        assert any("Weak evidence" in r for r in result)

    def test_negative_position_factor_flagged(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=-0.15)
        result = _assess_risks(assessment, {})
        assert any("Below-average sector position" in r for r in result)

    def test_positive_position_factor_not_flagged(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=0.10)
        result = _assess_risks(assessment, {})
        assert not any("Below-average" in r for r in result)

    def test_risks_capped_at_five(self):
        assessment = MockAssessment(talent_concentration=0.35, position_factor=-0.2)
        justifications = {
            f"dim_{i}": MockJustification(level=2, level_name="Developing", evidence_strength="weak")
            for i in range(10)
        }
        result = _assess_risks(assessment, justifications)
        assert len(result) <= 5

    def test_no_risks_clean_company(self):
        assessment = MockAssessment(talent_concentration=0.1, position_factor=0.2)
        justifications = {
            "data_infrastructure": MockJustification(level=4, level_name="Good", evidence_strength="strong"),
        }
        result = _assess_risks(assessment, justifications)
        assert result == []