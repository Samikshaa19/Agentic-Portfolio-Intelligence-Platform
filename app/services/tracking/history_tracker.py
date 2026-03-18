"""
Tracks assessment snapshots over time in Snowflake.
Every CS3 scoring event is saved for trend analysis and agent queries.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional
import structlog

from app.services.snowflake import get_connection
from app.config import get_settings

logger = structlog.get_logger(__name__)


@dataclass
class AssessmentSnapshot:
    """
    Single scoring event snapshot.

    Captures one moment in time when CS3 scored a company.
    Used for trend analysis and historical comparison.
    """
    company_id: str
    company_name: str
    overall_score: float
    dimension_scores: Dict[str, float]
    fund_id: str = "default"
    assessment_date: datetime = field(default_factory=datetime.utcnow)
    notes: Optional[str] = None
    assessment_id: Optional[str] = None  # Set by database on insert


# ──────────────────────────────────────────────────────────────────────────────
# History Tracker
# ──────────────────────────────────────────────────────────────────────────────

class AssessmentHistoryTracker:
    """
    Manages assessment history in Snowflake.

    Stores every CS3 scoring event as a snapshot for:
    - Dashboard trend visualization
    - Agent historical queries
    - Score change detection
    - Audit trail

    Usage:
        tracker = AssessmentHistoryTracker()
        await tracker.initialize()

        snapshot = AssessmentSnapshot(
            company_id="comp-123",
            company_name="NVIDIA",
            overall_score=78.5,
            dimension_scores={"leadership": 80.0, "culture": 75.0}
        )
        assessment_id = await tracker.store_snapshot(snapshot)
    """

    TABLE_NAME = "assessment_history"

    def __init__(self):
        """Initialize tracker with Snowflake connection from CS1 service."""
        self.settings = get_settings()
        logger.info("assessment_history_tracker_initialized")

    async def initialize(self) -> None:
        """
        Create assessment_history table if it doesn't exist.

        Table schema:
        - assessment_id: UUID primary key
        - company_id: UUID foreign key to companies
        - company_name: VARCHAR for display
        - fund_id: VARCHAR for portfolio grouping
        - overall_score: FLOAT for Org-AI-R score
        - dimension_scores: VARIANT for JSON dimension breakdown
        - assessment_date: TIMESTAMP_TZ for temporal ordering
        - notes: TEXT for optional metadata
        """
        logger.info("initializing_assessment_history_table")

        create_table_sql = f"""
        CREATE TABLE IF NOT EXISTS {self.settings.SNOWFLAKE_DATABASE}.{self.settings.SNOWFLAKE_SCHEMA}.{self.TABLE_NAME} (
            assessment_id VARCHAR(36) PRIMARY KEY,
            company_id VARCHAR(36) NOT NULL,
            company_name VARCHAR(255) NOT NULL,
            fund_id VARCHAR(255) NOT NULL DEFAULT 'default',
            overall_score FLOAT NOT NULL,
            dimension_scores VARIANT NOT NULL,
            assessment_date TIMESTAMP_TZ NOT NULL DEFAULT CURRENT_TIMESTAMP(),
            notes TEXT,
            created_at TIMESTAMP_TZ DEFAULT CURRENT_TIMESTAMP()
        )
        """

        conn = None
        cursor = None
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(create_table_sql)
            conn.commit()
            logger.info("assessment_history_table_ready", table=self.TABLE_NAME)
        except Exception as e:
            logger.error("table_initialization_failed", error=str(e))
            raise
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    async def store_snapshot(self, snapshot: AssessmentSnapshot) -> str:
        """
        Store a new assessment snapshot.

        Args:
            snapshot: AssessmentSnapshot with company scores

        Returns:
            UUID of the stored assessment

        Raises:
            Exception if database write fails
        """
        assessment_id = str(uuid.uuid4())

        logger.info(
            "storing_snapshot",
            assessment_id=assessment_id,
            company_id=snapshot.company_id,
            company_name=snapshot.company_name,
            overall_score=snapshot.overall_score,
        )

        # Convert dimension scores to JSON string for VARIANT column
        dimension_scores_json = json.dumps(snapshot.dimension_scores)

        insert_sql = f"""
        INSERT INTO {self.settings.SNOWFLAKE_DATABASE}.{self.settings.SNOWFLAKE_SCHEMA}.{self.TABLE_NAME}
        (assessment_id, company_id, company_name, fund_id, overall_score,
         dimension_scores, assessment_date, notes)
        SELECT %s, %s, %s, %s, %s, PARSE_JSON(%s), %s, %s
        """

        conn = None
        cursor = None
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(
                insert_sql,
                (
                    assessment_id,
                    snapshot.company_id,
                    snapshot.company_name,
                    snapshot.fund_id,
                    snapshot.overall_score,
                    dimension_scores_json,
                    snapshot.assessment_date,
                    snapshot.notes,
                ),
            )
            conn.commit()

            logger.info(
                "snapshot_stored",
                assessment_id=assessment_id,
                company_name=snapshot.company_name,
            )
            return assessment_id

        except Exception as e:
            logger.error(
                "snapshot_storage_failed",
                assessment_id=assessment_id,
                error=str(e),
            )
            if conn:
                conn.rollback()
            raise
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    async def get_company_history(
        self,
        company_id: str,
        limit: int = 20,
    ) -> List[AssessmentSnapshot]:
        """
        Get assessment history for a company, most recent first.

        Args:
            company_id: Company UUID
            limit: Maximum number of snapshots to return

        Returns:
            List of AssessmentSnapshot objects ordered by date DESC
        """
        logger.info("fetching_company_history", company_id=company_id, limit=limit)

        query_sql = f"""
        SELECT
            assessment_id,
            company_id,
            company_name,
            fund_id,
            overall_score,
            dimension_scores::VARCHAR as dimension_scores_json,
            assessment_date,
            notes
        FROM {self.settings.SNOWFLAKE_DATABASE}.{self.settings.SNOWFLAKE_SCHEMA}.{self.TABLE_NAME}
        WHERE company_id = %s
        ORDER BY assessment_date DESC
        LIMIT %s
        """

        conn = None
        cursor = None
        try:
            conn = get_connection()
            cursor = conn.cursor()
            cursor.execute(query_sql, (company_id, limit))
            rows = cursor.fetchall()

            snapshots = []
            for row in rows:
                dimension_scores = json.loads(row[5]) if row[5] else {}

                snapshot = AssessmentSnapshot(
                    assessment_id=row[0],
                    company_id=row[1],
                    company_name=row[2],
                    fund_id=row[3],
                    overall_score=float(row[4]),
                    dimension_scores=dimension_scores,
                    assessment_date=row[6],
                    notes=row[7],
                )
                snapshots.append(snapshot)

            logger.info(
                "company_history_fetched",
                company_id=company_id,
                count=len(snapshots),
            )
            return snapshots

        except Exception as e:
            logger.error(
                "history_fetch_failed",
                company_id=company_id,
                error=str(e),
            )
            raise
        finally:
            if cursor:
                cursor.close()
            if conn:
                conn.close()

    async def get_latest_assessment(
        self,
        company_id: str,
    ) -> Optional[AssessmentSnapshot]:
        """
        Get the most recent assessment for a company.

        Args:
            company_id: Company UUID

        Returns:
            AssessmentSnapshot or None if no assessments exist
        """
        logger.info("fetching_latest_assessment", company_id=company_id)

        history = await self.get_company_history(company_id, limit=1)

        if history:
            logger.info(
                "latest_assessment_found",
                company_id=company_id,
                score=history[0].overall_score,
            )
            return history[0]
        else:
            logger.warning("no_assessments_found", company_id=company_id)
            return None

    async def get_score_trend(
        self,
        company_id: str,
        periods: int = 5,
    ) -> List[Dict[str, any]]:
        """
        Get score trend over time for charting.

        Args:
            company_id: Company UUID
            periods: Number of historical periods to return

        Returns:
            List of dicts with 'date' and 'score' keys, chronological order
            Example: [
                {"date": "2024-01-15T10:30:00Z", "score": 72.5},
                {"date": "2024-02-15T11:20:00Z", "score": 74.2},
            ]
        """
        logger.info("fetching_score_trend", company_id=company_id, periods=periods)

        # Get snapshots in reverse chronological order
        snapshots = await self.get_company_history(company_id, limit=periods)

        # Convert to trend format (chronological for charting)
        trend = [
            {
                "date": snapshot.assessment_date.isoformat(),
                "score": snapshot.overall_score,
                "assessment_id": snapshot.assessment_id,
            }
            for snapshot in reversed(snapshots)  # Oldest first for trend line
        ]

        logger.info(
            "score_trend_fetched",
            company_id=company_id,
            data_points=len(trend),
        )
        return trend


# ──────────────────────────────────────────────────────────────────────────────
# Singleton Factory
# ──────────────────────────────────────────────────────────────────────────────

_tracker_instance: Optional[AssessmentHistoryTracker] = None


def get_history_tracker() -> AssessmentHistoryTracker:
    """
    Get the singleton AssessmentHistoryTracker instance.

    Returns:
        Shared tracker instance
    """
    global _tracker_instance
    if _tracker_instance is None:
        _tracker_instance = AssessmentHistoryTracker()
        logger.info("created_new_history_tracker_instance")
    return _tracker_instance
