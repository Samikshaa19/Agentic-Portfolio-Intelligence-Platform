"""
Tests for PortfolioDataService — CS5 integration layer

CS1 / CS2 / CS3 / HybridRetriever / ModelRouter are all mocked so no live
services or ChromaDB are required.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ── Fixture ───────────────────────────────────────────────────────────────────

@pytest.fixture
def svc():
    """
    Return a PortfolioDataService whose expensive dependencies are mocked.

    We patch the four classes *before* __init__ runs so no real HTTP calls,
    ChromaDB access, or LLM initialisation take place.
    """
    with (
        patch("app.services.integration.portfolio_data_service.CS1CompanyService"),
        patch("app.services.integration.portfolio_data_service.CS2Client"),
        patch("app.services.integration.portfolio_data_service.CS3Client"),
        patch("app.services.integration.portfolio_data_service.HybridRetriever"),
        patch("app.services.integration.portfolio_data_service.ModelRouter"),
    ):
        from app.services.integration.portfolio_data_service import PortfolioDataService
        return PortfolioDataService(api_url="http://localhost:8000", chroma_dir="/tmp/test")


# ── Test 1 ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_dimension_scores_returns_empty_when_no_assessment(svc):
    """
    get_dimension_scores() must return {} when get_assessment() yields None
    (i.e. company not found or CS3 unavailable).
    """
    with patch.object(svc, "get_assessment", return_value=None):
        result = await svc.get_dimension_scores("NVDA")

    assert result == {}


# ── Test 2 ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_company_view_returns_none_when_company_not_found(svc):
    """
    get_company_view() must return None when CS1 returns None for the ticker.

    get_company_view() uses self._cs1 directly (not _resolve_company), so we
    replace the CS1 async context manager with one whose get_company_context
    returns None.
    """
    mock_cs1 = AsyncMock()
    mock_cs1.get_company_context = AsyncMock(return_value=None)
    mock_cs1.__aenter__ = AsyncMock(return_value=mock_cs1)
    mock_cs1.__aexit__ = AsyncMock(return_value=None)
    svc._cs1 = mock_cs1

    result = await svc.get_company_view("UNKNOWN")

    assert result is None


# ── Test 3 ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_portfolio_view_returns_empty_when_no_companies(svc):
    """
    get_portfolio_view() must return [] when CS1 reports an empty portfolio.
    """
    # Build a mock CS1 async context manager that returns an empty portfolio
    mock_portfolio = MagicMock()
    mock_portfolio.companies = []

    mock_cs1 = AsyncMock()
    mock_cs1.get_all_companies = AsyncMock(return_value=mock_portfolio)
    mock_cs1.__aenter__ = AsyncMock(return_value=mock_cs1)
    mock_cs1.__aexit__ = AsyncMock(return_value=None)

    svc._cs1 = mock_cs1

    result = await svc.get_portfolio_view()

    assert result == []
