"""
tests/cs5/test_lp_letter_generator.py

Tests for BONUS: LP Letter Generator (Member C)
Run: pytest tests/cs5/test_lp_letter_generator.py -v
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent.parent))


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def sample_payload():
    return {
        "fund_name":      "PE Org-AI-R Fund I",
        "fund_manager":   "Portfolio Management Team",
        "letter_date":    "March 25, 2026",
        "ticker":         "NVDA",
        "company_name":   "NVIDIA Corporation",
        "sector":         "Technology",
        "org_air":        92.1,
        "vr_score":       88.4,
        "recommendation": "BUY",
        "executive_summary": "NVIDIA demonstrates exceptional AI readiness with an Org-AI-R score of 92.1.",
        "key_strengths":  ["Industry-leading GPU architecture", "Deep enterprise AI partnerships"],
        "key_risks":      ["Export restrictions", "Customer concentration"],
        "dimension_scores": {
            "leadership": 85.0, "culture": 78.0,
            "technology_stack": 95.0, "talent": 88.0,
            "data_infrastructure": 92.0, "ai_governance": 80.0,
            "market_position": 91.0,
        },
        "total_evidence_count":  42,
        "avg_evidence_strength": "strong",
    }


@pytest.fixture
def mock_company_view():
    v = MagicMock()
    v.name    = "NVIDIA Corporation"
    v.sector  = "Technology"
    v.org_air = 92.1
    return v


@pytest.fixture
def mock_assessment():
    a = MagicMock()
    a.vr_score = 88.4
    return a


@pytest.fixture
def mock_ic_package():
    p = MagicMock()
    p.recommendation        = "BUY"
    p.executive_summary     = "NVIDIA demonstrates exceptional AI readiness."
    p.key_strengths         = ["Strong GPU architecture", "Deep AI partnerships"]
    p.key_risks             = ["Export restrictions", "Customer concentration"]
    p.total_evidence_count  = 42
    p.avg_evidence_strength = "strong"
    return p


# ── Imports ───────────────────────────────────────────────────────────────────

class TestImports:
    def test_module_importable(self):
        from lp_letter_generator import lp_letter_generator  # noqa

    def test_generate_lp_letter_callable(self):
        from lp_letter_generator.lp_letter_generator import generate_lp_letter
        assert callable(generate_lp_letter)

    def test_render_button_callable(self):
        from lp_letter_generator.lp_letter_generator import render_lp_letter_download_button
        assert callable(render_lp_letter_download_button)

    def test_package_init_exports(self):
        from lp_letter_generator import generate_lp_letter, render_lp_letter_download_button
        assert callable(generate_lp_letter)
        assert callable(render_lp_letter_download_button)


# ── _build_letter_payload ─────────────────────────────────────────────────────

class TestBuildLetterPayload:
    @pytest.mark.asyncio
    async def test_returns_dict(self, mock_company_view, mock_assessment, mock_ic_package):
        from lp_letter_generator.lp_letter_generator import _build_letter_payload
        with patch("lp_letter_generator.lp_letter_generator.PortfolioDataService") as S, \
             patch("lp_letter_generator.lp_letter_generator.ICOrchestrator") as O, \
             patch("lp_letter_generator.lp_letter_generator.HybridRetriever"):
            S.return_value.get_company_view     = AsyncMock(return_value=mock_company_view)
            S.return_value.get_assessment       = AsyncMock(return_value=mock_assessment)
            S.return_value.get_dimension_scores = AsyncMock(return_value={"leadership": 85.0})
            O.return_value.prepare_meeting      = AsyncMock(return_value=mock_ic_package)
            result = await _build_letter_payload("NVDA", "Fund I", "Manager")
        assert isinstance(result, dict)

    @pytest.mark.asyncio
    async def test_all_required_keys_present(self, mock_company_view, mock_assessment, mock_ic_package):
        from lp_letter_generator.lp_letter_generator import _build_letter_payload
        with patch("lp_letter_generator.lp_letter_generator.PortfolioDataService") as S, \
             patch("lp_letter_generator.lp_letter_generator.ICOrchestrator") as O, \
             patch("lp_letter_generator.lp_letter_generator.HybridRetriever"):
            S.return_value.get_company_view     = AsyncMock(return_value=mock_company_view)
            S.return_value.get_assessment       = AsyncMock(return_value=mock_assessment)
            S.return_value.get_dimension_scores = AsyncMock(return_value={})
            O.return_value.prepare_meeting      = AsyncMock(return_value=mock_ic_package)
            result = await _build_letter_payload("NVDA", "Fund I", "Manager")
        for key in ["fund_name", "ticker", "company_name", "sector", "org_air",
                    "vr_score", "recommendation", "executive_summary",
                    "key_strengths", "key_risks", "dimension_scores",
                    "total_evidence_count", "avg_evidence_strength"]:
            assert key in result, f"Missing key: {key}"

    @pytest.mark.asyncio
    async def test_raises_on_unknown_ticker(self):
        from lp_letter_generator.lp_letter_generator import _build_letter_payload
        with patch("lp_letter_generator.lp_letter_generator.PortfolioDataService") as S, \
             patch("lp_letter_generator.lp_letter_generator.HybridRetriever"):
            S.return_value.get_company_view = AsyncMock(return_value=None)
            with pytest.raises(ValueError, match="not found"):
                await _build_letter_payload("FAKE", "Fund I", "Manager")

    @pytest.mark.asyncio
    async def test_scores_are_rounded(self, mock_company_view, mock_assessment, mock_ic_package):
        from lp_letter_generator.lp_letter_generator import _build_letter_payload
        mock_company_view.org_air = 92.12345
        mock_assessment.vr_score  = 88.987
        with patch("lp_letter_generator.lp_letter_generator.PortfolioDataService") as S, \
             patch("lp_letter_generator.lp_letter_generator.ICOrchestrator") as O, \
             patch("lp_letter_generator.lp_letter_generator.HybridRetriever"):
            S.return_value.get_company_view     = AsyncMock(return_value=mock_company_view)
            S.return_value.get_assessment       = AsyncMock(return_value=mock_assessment)
            S.return_value.get_dimension_scores = AsyncMock(return_value={})
            O.return_value.prepare_meeting      = AsyncMock(return_value=mock_ic_package)
            result = await _build_letter_payload("NVDA", "Fund I", "Manager")
        assert result["org_air"]  == round(92.12345, 1)
        assert result["vr_score"] == round(88.987, 1)

    @pytest.mark.asyncio
    async def test_fund_name_in_payload(self, mock_company_view, mock_assessment, mock_ic_package):
        from lp_letter_generator.lp_letter_generator import _build_letter_payload
        with patch("lp_letter_generator.lp_letter_generator.PortfolioDataService") as S, \
             patch("lp_letter_generator.lp_letter_generator.ICOrchestrator") as O, \
             patch("lp_letter_generator.lp_letter_generator.HybridRetriever"):
            S.return_value.get_company_view     = AsyncMock(return_value=mock_company_view)
            S.return_value.get_assessment       = AsyncMock(return_value=mock_assessment)
            S.return_value.get_dimension_scores = AsyncMock(return_value={})
            O.return_value.prepare_meeting      = AsyncMock(return_value=mock_ic_package)
            result = await _build_letter_payload("NVDA", "My Custom Fund", "Manager")
        assert result["fund_name"] == "My Custom Fund"


# ── _score_colour ─────────────────────────────────────────────────────────────

class TestScoreColour:
    def test_green_above_70(self):
        from lp_letter_generator.lp_letter_generator import _score_colour
        r, g, b = _score_colour(92.1)
        assert g > r and g > b

    def test_amber_50_to_69(self):
        from lp_letter_generator.lp_letter_generator import _score_colour
        r, g, b = _score_colour(60.0)
        assert r > b

    def test_red_below_50(self):
        from lp_letter_generator.lp_letter_generator import _score_colour
        r, g, b = _score_colour(30.0)
        assert r > g and r > b

    def test_boundary_70_is_green(self):
        from lp_letter_generator.lp_letter_generator import _score_colour
        assert _score_colour(70.0) == _score_colour(80.0)

    def test_boundary_50_is_amber(self):
        from lp_letter_generator.lp_letter_generator import _score_colour
        assert _score_colour(50.0) == _score_colour(60.0)


# ── PDF builder ───────────────────────────────────────────────────────────────

class TestLPLetterPDF:
    def test_build_produces_pdf_bytes(self, sample_payload, tmp_path):
        from lp_letter_generator.lp_letter_generator import _LPLetterPDF
        pdf = _LPLetterPDF(data=sample_payload)
        pdf.build()
        out = str(tmp_path / "test.pdf")
        pdf.output(out)
        assert Path(out).exists()
        assert Path(out).stat().st_size > 1000

    def test_pdf_starts_with_pdf_header(self, sample_payload, tmp_path):
        from lp_letter_generator.lp_letter_generator import _LPLetterPDF
        pdf = _LPLetterPDF(data=sample_payload)
        pdf.build()
        out = str(tmp_path / "test.pdf")
        pdf.output(out)
        with open(out, "rb") as f:
            assert f.read(4) == b"%PDF"

    def test_build_with_empty_dimension_scores(self, sample_payload, tmp_path):
        from lp_letter_generator.lp_letter_generator import _LPLetterPDF
        sample_payload["dimension_scores"] = {}
        pdf = _LPLetterPDF(data=sample_payload)
        pdf.build()
        out = str(tmp_path / "test.pdf")
        pdf.output(out)
        assert Path(out).exists()

    def test_build_with_pass_recommendation(self, sample_payload, tmp_path):
        from lp_letter_generator.lp_letter_generator import _LPLetterPDF
        sample_payload["recommendation"] = "PASS"
        pdf = _LPLetterPDF(data=sample_payload)
        pdf.build()
        out = str(tmp_path / "test.pdf")
        pdf.output(out)
        assert Path(out).exists()


# ── generate_lp_letter ────────────────────────────────────────────────────────

class TestGenerateLpLetter:
    @pytest.mark.asyncio
    async def test_returns_str_path(self, mock_company_view, mock_assessment, mock_ic_package, tmp_path):
        from lp_letter_generator.lp_letter_generator import generate_lp_letter
        out = str(tmp_path / "letter.pdf")
        with patch("lp_letter_generator.lp_letter_generator.PortfolioDataService") as S, \
             patch("lp_letter_generator.lp_letter_generator.ICOrchestrator") as O, \
             patch("lp_letter_generator.lp_letter_generator.HybridRetriever"):
            S.return_value.get_company_view     = AsyncMock(return_value=mock_company_view)
            S.return_value.get_assessment       = AsyncMock(return_value=mock_assessment)
            S.return_value.get_dimension_scores = AsyncMock(return_value={})
            O.return_value.prepare_meeting      = AsyncMock(return_value=mock_ic_package)
            result = await generate_lp_letter("NVDA", output_path=out)
        assert isinstance(result, str)
        assert result.endswith(".pdf")

    @pytest.mark.asyncio
    async def test_output_file_created(self, mock_company_view, mock_assessment, mock_ic_package, tmp_path):
        from lp_letter_generator.lp_letter_generator import generate_lp_letter
        out = str(tmp_path / "letter.pdf")
        with patch("lp_letter_generator.lp_letter_generator.PortfolioDataService") as S, \
             patch("lp_letter_generator.lp_letter_generator.ICOrchestrator") as O, \
             patch("lp_letter_generator.lp_letter_generator.HybridRetriever"):
            S.return_value.get_company_view     = AsyncMock(return_value=mock_company_view)
            S.return_value.get_assessment       = AsyncMock(return_value=mock_assessment)
            S.return_value.get_dimension_scores = AsyncMock(return_value={})
            O.return_value.prepare_meeting      = AsyncMock(return_value=mock_ic_package)
            await generate_lp_letter("NVDA", output_path=out)
        assert Path(out).exists()
        assert Path(out).stat().st_size > 0

    @pytest.mark.asyncio
    async def test_default_path_contains_ticker(self, mock_company_view, mock_assessment, mock_ic_package):
        from lp_letter_generator.lp_letter_generator import generate_lp_letter
        with patch("lp_letter_generator.lp_letter_generator.PortfolioDataService") as S, \
             patch("lp_letter_generator.lp_letter_generator.ICOrchestrator") as O, \
             patch("lp_letter_generator.lp_letter_generator.HybridRetriever"):
            S.return_value.get_company_view     = AsyncMock(return_value=mock_company_view)
            S.return_value.get_assessment       = AsyncMock(return_value=mock_assessment)
            S.return_value.get_dimension_scores = AsyncMock(return_value={})
            O.return_value.prepare_meeting      = AsyncMock(return_value=mock_ic_package)
            result = await generate_lp_letter("NVDA")
        assert "NVDA" in result

    @pytest.mark.asyncio
    async def test_raises_on_unknown_ticker(self):
        from lp_letter_generator.lp_letter_generator import generate_lp_letter
        with patch("lp_letter_generator.lp_letter_generator.PortfolioDataService") as S, \
             patch("lp_letter_generator.lp_letter_generator.HybridRetriever"):
            S.return_value.get_company_view = AsyncMock(return_value=None)
            with pytest.raises(ValueError, match="not found"):
                await generate_lp_letter("FAKE")


# ── Payload validation ────────────────────────────────────────────────────────

class TestPayloadValidation:
    def test_recommendation_valid(self, sample_payload):
        assert sample_payload["recommendation"] in ("BUY", "HOLD", "PASS")

    def test_org_air_in_range(self, sample_payload):
        assert 0.0 <= sample_payload["org_air"] <= 100.0

    def test_vr_score_in_range(self, sample_payload):
        assert 0.0 <= sample_payload["vr_score"] <= 100.0

    def test_dimension_scores_in_range(self, sample_payload):
        for k, v in sample_payload["dimension_scores"].items():
            assert 0.0 <= v <= 100.0, f"{k}={v} out of range"

    def test_strengths_non_empty(self, sample_payload):
        assert len(sample_payload["key_strengths"]) > 0

    def test_risks_non_empty(self, sample_payload):
        assert len(sample_payload["key_risks"]) > 0

    def test_payload_json_serialisable(self, sample_payload):
        dumped = json.dumps(sample_payload)
        loaded = json.loads(dumped)
        assert loaded["ticker"] == "NVDA"