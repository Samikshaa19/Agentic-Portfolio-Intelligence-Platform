"""
tests/cs4/test_cs3_client.py

Basic tests for CS3Client.
No live HTTP calls — all responses are mocked.

Run:
    poetry run pytest tests/cs4/test_cs3_client.py -v
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.models.enums import Dimension, ScoreLevel
from app.services.integration.cs3_client import CS3Client, CompanyAssessment, DimensionScore    



def make_dim_data(score: float = 75.0) -> dict:
    return {
        "score": score,
        "ci_lower": score - 3.0,
        "ci_upper": score + 3.0,
        "contribution_count": 5,
        "last_updated": "2024-01-01",
    }


def make_org_air_response() -> dict:
    return {
        "assessment_date": "2024-01-15",
        "vr_score": 82.0,
        "hr_score": 70.0,
        "synergy_score": 65.0,
        "org_air_score": 78.5,
        "ci_lower": 75.0,
        "ci_upper": 85.0,
        "talent_concentration": 0.35,
        "position_factor": 0.15,
        "dimension_scores": {
            "data_infrastructure": make_dim_data(85.0),
            "ai_governance":       make_dim_data(72.0),
            "technology_stack":    make_dim_data(90.0),
            "talent":              make_dim_data(68.0),
            "leadership":          make_dim_data(75.0),
            "use_case_portfolio":  make_dim_data(60.0),
            "culture":             make_dim_data(55.0),
        },
    }


def make_dimensions_response() -> dict:
    return {
        "dimension_scores": {
            "data_infrastructure": make_dim_data(85.0),
            "talent":              make_dim_data(68.0),
        }
    }


def mock_response(data: dict, status_code: int = 200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = data
    resp.raise_for_status = MagicMock()
    return resp


# ---------------------------------------------------------------------------
# Fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def client():
    c = CS3Client(base_url="http://test-cs3")
    c._client = MagicMock()
    c._client.get = AsyncMock()
    return c


# ---------------------------------------------------------------------------
# Initialisation
# ---------------------------------------------------------------------------

class TestInit:
    def test_trailing_slash_stripped(self):
        c = CS3Client(base_url="http://localhost:8000/")
        assert c.base_url == "http://localhost:8000"

    def test_default_base_url(self):
        c = CS3Client()
        assert c.base_url == "http://localhost:8000"

    def test_custom_base_url(self):
        c = CS3Client(base_url="http://my-cs3:9000")
        assert c.base_url == "http://my-cs3:9000"


# ---------------------------------------------------------------------------
# get_assessment
# ---------------------------------------------------------------------------

class TestGetAssessment:

    async def test_returns_company_assessment(self, client):
        client._client.get.return_value = mock_response(make_org_air_response())
        result = await client.get_assessment("NVDA")
        assert isinstance(result, CompanyAssessment)
        assert result.company_id == "NVDA"

    async def test_scores_mapped_correctly(self, client):
        client._client.get.return_value = mock_response(make_org_air_response())
        result = await client.get_assessment("NVDA")
        assert result.vr_score == 82.0
        assert result.hr_score == 70.0
        assert result.synergy_score == 65.0
        assert result.org_air_score == 78.5

    async def test_confidence_interval_from_response(self, client):
        client._client.get.return_value = mock_response(make_org_air_response())
        result = await client.get_assessment("NVDA")
        assert result.confidence_interval == (75.0, 85.0)

    async def test_ci_defaults_when_absent(self, client):
        data = make_org_air_response()
        del data["ci_lower"]
        del data["ci_upper"]
        client._client.get.return_value = mock_response(data)
        result = await client.get_assessment("NVDA")
        vr = result.vr_score
        assert result.confidence_interval == (max(0.0, vr - 5), min(100.0, vr + 5))

    async def test_dimension_scores_parsed(self, client):
        client._client.get.return_value = mock_response(make_org_air_response())
        result = await client.get_assessment("NVDA")
        assert Dimension.DATA_INFRASTRUCTURE in result.dimension_scores
        assert Dimension.TALENT in result.dimension_scores

    async def test_talent_concentration_and_position_factor(self, client):
        client._client.get.return_value = mock_response(make_org_air_response())
        result = await client.get_assessment("NVDA")
        assert result.talent_concentration == 0.35
        assert result.position_factor == 0.15

    async def test_calls_correct_url(self, client):
        client._client.get.return_value = mock_response(make_org_air_response())
        await client.get_assessment("AAPL")
        call_url = client._client.get.call_args[0][0]
        assert call_url == "http://test-cs3/api/v1/scoring/companies/AAPL/org-air"

    async def test_falls_back_to_final_score(self, client):
        data = make_org_air_response()
        del data["org_air_score"]
        data["final_score"] = 55.0
        client._client.get.return_value = mock_response(data)
        result = await client.get_assessment("X")
        assert result.org_air_score == 55.0

    async def test_unknown_dimension_skipped(self, client):
        data = make_org_air_response()
        data["dimension_scores"]["not_a_real_dim"] = make_dim_data(50.0)
        client._client.get.return_value = mock_response(data)
        result = await client.get_assessment("NVDA")
        assert all(isinstance(k, Dimension) for k in result.dimension_scores)


# ---------------------------------------------------------------------------
# get_dimension_score
# ---------------------------------------------------------------------------

class TestGetDimensionScore:

    async def test_returns_correct_dimension(self, client):
        client._client.get.return_value = mock_response(make_dimensions_response())
        result = await client.get_dimension_score("NVDA", Dimension.DATA_INFRASTRUCTURE)
        assert result.dimension == Dimension.DATA_INFRASTRUCTURE

    async def test_score_value_correct(self, client):
        client._client.get.return_value = mock_response(make_dimensions_response())
        result = await client.get_dimension_score("NVDA", Dimension.DATA_INFRASTRUCTURE)
        assert result.score == pytest.approx(85.0)

    async def test_raises_for_missing_dimension(self, client):
        client._client.get.return_value = mock_response({"dimension_scores": {}})
        with pytest.raises(ValueError, match="not found in CS3 response"):
            await client.get_dimension_score("NVDA", Dimension.TALENT)

    async def test_calls_correct_url(self, client):
        client._client.get.return_value = mock_response(make_dimensions_response())
        await client.get_dimension_score("MSFT", Dimension.DATA_INFRASTRUCTURE)
        call_url = client._client.get.call_args[0][0]
        assert call_url == "http://test-cs3/api/v1/scoring/companies/MSFT/dimensions"


# ---------------------------------------------------------------------------
# get_rubric
# ---------------------------------------------------------------------------

class TestGetRubric:

    async def test_returns_rubric_criteria_list(self, client):
        results = await client.get_rubric(Dimension.DATA_INFRASTRUCTURE)
        assert isinstance(results, list)
        assert len(results) > 0

    async def test_all_five_levels_returned_by_default(self, client):
        results = await client.get_rubric(Dimension.DATA_INFRASTRUCTURE)
        levels = {r.level for r in results}
        assert len(levels) == 5

    async def test_single_level_filter(self, client):
        results = await client.get_rubric(
            Dimension.DATA_INFRASTRUCTURE, level=ScoreLevel.LEVEL_5
        )
        assert len(results) == 1
        assert results[0].level == ScoreLevel.LEVEL_5

    async def test_keywords_are_list_of_strings(self, client):
        results = await client.get_rubric(Dimension.AI_GOVERNANCE)
        for r in results:
            assert isinstance(r.keywords, list)
            assert all(isinstance(k, str) for k in r.keywords)

    async def test_no_http_call_made(self, client):
        await client.get_rubric(Dimension.TALENT)
        client._client.get.assert_not_called()

    async def test_unknown_dimension_returns_empty(self, client):
        with patch("app.services.integration.cs3_client.RUBRIC_KEYWORDS", {}):
            results = await client.get_rubric(Dimension.CULTURE)
        assert results == []


# ---------------------------------------------------------------------------
# _parse_dimension_scores
# ---------------------------------------------------------------------------

class TestParseDimensionScores:

    def test_valid_dimensions_parsed(self, client):
        raw = {
            "data_infrastructure": make_dim_data(80.0),
            "talent":              make_dim_data(55.0),
        }
        result = client._parse_dimension_scores(raw)
        assert Dimension.DATA_INFRASTRUCTURE in result
        assert Dimension.TALENT in result

    def test_unknown_dimension_skipped(self, client):
        raw = {
            "data_infrastructure": make_dim_data(80.0),
            "bogus_dimension":     make_dim_data(50.0),
        }
        result = client._parse_dimension_scores(raw)
        assert len(result) == 1
        assert Dimension.DATA_INFRASTRUCTURE in result

    def test_scalar_score_handled(self, client):
        raw = {"data_infrastructure": 72.5}
        result = client._parse_dimension_scores(raw)
        assert Dimension.DATA_INFRASTRUCTURE in result
        assert result[Dimension.DATA_INFRASTRUCTURE].score == pytest.approx(72.5)

    def test_empty_input_returns_empty_dict(self, client):
        assert client._parse_dimension_scores({}) == {}


# ---------------------------------------------------------------------------
# _parse_single_dimension
# ---------------------------------------------------------------------------

class TestParseSingleDimension:

    def test_score_assigned(self):
        ds = CS3Client._parse_single_dimension(Dimension.LEADERSHIP, make_dim_data(65.0))
        assert ds.score == pytest.approx(65.0)

    def test_level_derived_from_score(self):
        ds = CS3Client._parse_single_dimension(Dimension.LEADERSHIP, make_dim_data(65.0))
        assert ds.level == ScoreLevel.LEVEL_4  # 65 → LEVEL_4 (60-79)

    def test_level_5_for_high_score(self):
        ds = CS3Client._parse_single_dimension(Dimension.TALENT, make_dim_data(90.0))
        assert ds.level == ScoreLevel.LEVEL_5

    def test_level_1_for_low_score(self):
        ds = CS3Client._parse_single_dimension(Dimension.CULTURE, make_dim_data(10.0))
        assert ds.level == ScoreLevel.LEVEL_1

    def test_ci_from_response(self):
        dim_data = {"score": 70.0, "ci_lower": 65.0, "ci_upper": 75.0,
                    "contribution_count": 3, "last_updated": ""}
        ds = CS3Client._parse_single_dimension(Dimension.AI_GOVERNANCE, dim_data)
        assert ds.confidence_interval == (65.0, 75.0)

    def test_ci_defaults_when_absent(self):
        dim_data = {"score": 50.0}
        ds = CS3Client._parse_single_dimension(Dimension.TECHNOLOGY_STACK, dim_data)
        margin = 50.0 * 0.07
        assert ds.confidence_interval[0] == pytest.approx(50.0 - margin)
        assert ds.confidence_interval[1] == pytest.approx(50.0 + margin)

    def test_evidence_count_from_contribution_count(self):
        dim_data = {"score": 60.0, "contribution_count": 12}
        ds = CS3Client._parse_single_dimension(Dimension.USE_CASE_PORTFOLIO, dim_data)
        assert ds.evidence_count == 12

    def test_evidence_count_defaults_to_zero(self):
        ds = CS3Client._parse_single_dimension(Dimension.TALENT, {"score": 40.0})
        assert ds.evidence_count == 0

    def test_dimension_set_correctly(self):
        ds = CS3Client._parse_single_dimension(Dimension.CULTURE, make_dim_data(55.0))
        assert ds.dimension == Dimension.CULTURE