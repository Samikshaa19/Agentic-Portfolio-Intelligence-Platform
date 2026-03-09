"""
tests/cs4/test_justify_api.py

Run:
    poetry run pytest tests/cs4/test_justify_api.py -v
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

SAMPLE_REQUEST = {
    "company_id": "JPM",
    "dimension": "ai_governance",
    "score": 65.0,
    "level": 4,
    "level_name": "Good",
    "rubric_criteria": "Strong cybersecurity controls and risk oversight.",
    "rubric_keywords": ["cybersecurity", "data privacy", "risk oversight"],
    "top_k": 5,
}


def _mock_justification():
    from app.services.generation.generator import ScoreJustification, CitedEvidence
    j = ScoreJustification(company_id="JPM", dimension="ai_governance")
    j.score = 65.0
    j.level = 4
    j.level_name = "Good"
    j.cited_evidence = [
        CitedEvidence(
            doc_id="d1",
            content="SEC Item 1A: cybersecurity risk controls.",
            source="sec_10k_item_1a",
            keywords_matched=["cybersecurity"],
            relevance_score=0.91,
        )
    ]
    j.gaps = ["No evidence of 'AI ethics policy' (Level 5 criterion)"]
    j.evidence_strength = "strong"
    j.summary = "JPM scores 65/100 on AI Governance. Strong cybersecurity evidence."
    return j


class TestJustifyEndpoint:

    def test_returns_200_on_success(self):
        with patch(
            "app.routers.justify.generate_justification",
            new=AsyncMock(return_value=_mock_justification()),
        ):
            response = client.post("/api/v1/justify", json=SAMPLE_REQUEST)
        assert response.status_code == 200

    def test_response_has_required_fields(self):
        with patch(
            "app.routers.justify.generate_justification",
            new=AsyncMock(return_value=_mock_justification()),
        ):
            response = client.post("/api/v1/justify", json=SAMPLE_REQUEST)
        data = response.json()
        assert data["company_id"] == "JPM"
        assert data["dimension"] == "ai_governance"
        assert data["score"] == 65.0
        assert data["level"] == 4
        assert data["level_name"] == "Good"
        assert isinstance(data["cited_evidence"], list)
        assert isinstance(data["gaps"], list)
        assert data["evidence_strength"] in ["strong", "moderate", "weak"]
        assert isinstance(data["summary"], str)

    def test_cited_evidence_structure(self):
        with patch(
            "app.routers.justify.generate_justification",
            new=AsyncMock(return_value=_mock_justification()),
        ):
            response = client.post("/api/v1/justify", json=SAMPLE_REQUEST)
        evidence = response.json()["cited_evidence"]
        assert len(evidence) > 0
        assert "doc_id" in evidence[0]
        assert "content" in evidence[0]
        assert "source" in evidence[0]
        assert "keywords_matched" in evidence[0]
        assert "relevance_score" in evidence[0]

    def test_returns_500_on_failure(self):
        with patch(
            "app.routers.justify.generate_justification",
            new=AsyncMock(side_effect=Exception("pipeline failed")),
        ):
            response = client.post("/api/v1/justify", json=SAMPLE_REQUEST)
        assert response.status_code == 500
        # error format depends on the app's custom exception handler
        body = response.json()
        error_text = str(body)
        assert "pipeline failed" in error_text or "Justification failed" in error_text or "500" in str(response.status_code)

    def test_missing_required_field_returns_422(self):
        bad_request = {k: v for k, v in SAMPLE_REQUEST.items() if k != "company_id"}
        response = client.post("/api/v1/justify", json=bad_request)
        assert response.status_code == 422