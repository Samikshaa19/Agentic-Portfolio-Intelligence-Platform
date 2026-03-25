"""
Tests for AssessmentHistoryTracker — Task 9.4

Snowflake is mocked via patch("...get_connection") so no live DB is needed.
"""
import json
import pytest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from app.services.tracking.history_tracker import (
    AssessmentSnapshot,
    AssessmentHistoryTracker,
)

COMPANY_ID = "test-company-123"


def _make_mock_conn():
    """Return a (conn, cursor) pair backed by MagicMock."""
    cursor = MagicMock()
    cursor.fetchall.return_value = []
    cursor.fetchone.return_value = None
    conn = MagicMock()
    conn.cursor.return_value = cursor
    return conn, cursor


@pytest.fixture
def tracker():
    with patch("app.services.tracking.history_tracker.get_settings") as mock_settings:
        mock_settings.return_value.SNOWFLAKE_DATABASE = "DB"
        mock_settings.return_value.SNOWFLAKE_SCHEMA = "SCHEMA"
        yield AssessmentHistoryTracker()


# ── Test 1 ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_initialize_creates_table(tracker):
    """initialize() must issue a CREATE TABLE IF NOT EXISTS statement."""
    conn, cursor = _make_mock_conn()
    with patch("app.services.tracking.history_tracker.get_connection", return_value=conn):
        await tracker.initialize()

    cursor.execute.assert_called_once()
    sql = cursor.execute.call_args[0][0]
    assert "CREATE TABLE IF NOT EXISTS" in sql
    assert "assessment_history" in sql


# ── Test 2 ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_store_snapshot_returns_uuid(tracker):
    """store_snapshot() must return a 36-character UUID string."""
    snapshot = AssessmentSnapshot(
        company_id=COMPANY_ID,
        company_name="Test Corp",
        overall_score=75.0,
        dimension_scores={"leadership": 80.0},
    )
    conn, cursor = _make_mock_conn()
    with patch("app.services.tracking.history_tracker.get_connection", return_value=conn):
        result = await tracker.store_snapshot(snapshot)

    assert isinstance(result, str)
    assert len(result) == 36  # UUID4 canonical form: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx


# ── Test 3 ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_company_history_returns_snapshots(tracker):
    """get_company_history() maps cursor rows → list[AssessmentSnapshot]."""
    now = datetime(2024, 1, 15, tzinfo=timezone.utc)
    fake_rows = [
        (
            "aid-1", COMPANY_ID, "Test Corp", "default",
            75.0, json.dumps({"leadership": 80.0}), now, "note",
        ),
    ]
    conn, cursor = _make_mock_conn()
    cursor.fetchall.return_value = fake_rows

    with patch("app.services.tracking.history_tracker.get_connection", return_value=conn):
        history = await tracker.get_company_history(COMPANY_ID, limit=10)

    assert len(history) == 1
    assert history[0].overall_score == 75.0
    assert history[0].company_id == COMPANY_ID
    assert history[0].assessment_id == "aid-1"


# ── Test 4 ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_latest_assessment_returns_none_when_empty(tracker):
    """get_latest_assessment() returns None when no rows exist."""
    conn, cursor = _make_mock_conn()
    cursor.fetchall.return_value = []

    with patch("app.services.tracking.history_tracker.get_connection", return_value=conn):
        result = await tracker.get_latest_assessment(COMPANY_ID)

    assert result is None


# ── Test 5 ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_score_trend_returns_chronological(tracker):
    """get_score_trend() returns items oldest-first with 'date' and 'score' keys."""
    now     = datetime(2024, 2, 15, tzinfo=timezone.utc)
    earlier = datetime(2024, 1, 15, tzinfo=timezone.utc)
    # fetchall returns DESC order (most recent first) — tracker reverses for charting
    fake_rows = [
        ("aid-2", COMPANY_ID, "Test Corp", "default",
         77.0, json.dumps({"leadership": 82.0}), now, None),
        ("aid-1", COMPANY_ID, "Test Corp", "default",
         72.0, json.dumps({"leadership": 76.0}), earlier, None),
    ]
    conn, cursor = _make_mock_conn()
    cursor.fetchall.return_value = fake_rows

    with patch("app.services.tracking.history_tracker.get_connection", return_value=conn):
        trend = await tracker.get_score_trend(COMPANY_ID, periods=5)

    assert len(trend) == 2
    assert "date" in trend[0] and "score" in trend[0]
    # oldest first after reversal
    assert trend[0]["score"] == 72.0
    assert trend[1]["score"] == 77.0
