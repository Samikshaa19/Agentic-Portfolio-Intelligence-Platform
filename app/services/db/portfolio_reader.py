"""
app/services/db/portfolio_reader.py

Direct Snowflake reader for portfolio dashboard.

Reads pre-computed scores from the assessments table instead of
triggering CS3 live computation. Scores are kept fresh by the
scoring_refresh Airflow DAG (runs every 6 hours).

Query joins:
    assessments  → final_score, vr_score, hr_score, synergy_score,
                   ci_lower, ci_upper, evidence_count, position_factor,
                   calculation_details (contains dimension_scores JSON)
    companies    → ticker, name, industry_id
    industries   → sector, h_r_base

Returns the same PortfolioCompanyView objects as PortfolioDataService
so the dashboard code needs zero changes beyond swapping the data source.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import structlog

from app.services.integration.portfolio_data_service import PortfolioCompanyView
from app.services.snowflake import get_connection
from app.config import get_settings

logger = structlog.get_logger(__name__)


def _fq(table: str) -> str:
    """Return fully-qualified Snowflake table name."""
    s = get_settings()
    return f"{s.SNOWFLAKE_DATABASE}.{s.SNOWFLAKE_SCHEMA}.{table}"


class PortfolioDBReader:
    """
    Reads pre-computed portfolio scores directly from Snowflake.

    This is the fast path for the portfolio dashboard — instead of
    calling CS3 which recomputes the full ML pipeline (60-120s per
    company), it reads the latest persisted assessment row (<1s total).

    The assessments table is kept current by scoring_refresh_dag.py
    which runs every 6 hours.
    """

    def get_all_companies(self) -> List[PortfolioCompanyView]:
        """
        Fetch all portfolio companies with their latest assessment scores.

        Returns:
            List of PortfolioCompanyView — same type as PortfolioDataService.
            Empty list if no assessments exist yet (run the DAG first).
        """
        logger.info("portfolio_db_reader_start")

        conn = None
        cur  = None
        try:
            conn = get_connection()
            cur  = conn.cursor()

            # Single query — joins companies + industries + latest assessment
            # Uses ROW_NUMBER() to get only the most recent assessment per company
            sql = f"""
                WITH latest AS (
                    SELECT
                        a.company_id,
                        a.final_score,
                        a.v_r_score,
                        a.hr_score,
                        a.synergy_score,
                        a.position_factor,
                        a.evidence_count,
                        a.ci_lower,
                        a.ci_upper,
                        a.calculation_details,
                        a.assessment_date,
                        ROW_NUMBER() OVER (
                            PARTITION BY a.company_id
                            ORDER BY a.created_at DESC
                        ) AS rn
                    FROM {_fq("assessments")} a
                )
                SELECT
                    c.id                        AS company_id,
                    c.ticker,
                    c.name,
                    i.sector,
                    c.position_factor           AS entry_position_factor,
                    l.final_score,
                    l.v_r_score,
                    l.hr_score,
                    l.synergy_score,
                    l.position_factor           AS current_position_factor,
                    l.evidence_count,
                    l.ci_lower,
                    l.ci_upper,
                    l.calculation_details,
                    l.assessment_date
                FROM latest l
                JOIN {_fq("companies")}  c ON l.company_id = c.id
                JOIN {_fq("industries")} i ON c.industry_id = i.id
                WHERE l.rn = 1
                  AND c.is_deleted = FALSE
                  AND l.final_score IS NOT NULL
                ORDER BY c.ticker
            """

            cur.execute(sql)
            rows = cur.fetchall()
            logger.info("portfolio_db_reader_rows_fetched", count=len(rows))

            views = []
            for row in rows:
                view = self._row_to_view(row)
                if view is not None:
                    views.append(view)

            logger.info("portfolio_db_reader_complete",
                        loaded=len(views), total_rows=len(rows))
            return views

        except Exception as e:
            logger.error("portfolio_db_reader_failed", error=str(e))
            raise

        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    def get_company(self, ticker: str) -> Optional[PortfolioCompanyView]:
        """
        Fetch a single company's latest assessment by ticker.

        Args:
            ticker: Company ticker symbol e.g. "NVDA"

        Returns:
            PortfolioCompanyView or None if not found / not yet scored.
        """
        logger.info("portfolio_db_reader_single_start", ticker=ticker)

        conn = None
        cur  = None
        try:
            conn = get_connection()
            cur  = conn.cursor()

            sql = f"""
                SELECT
                    c.id                        AS company_id,
                    c.ticker,
                    c.name,
                    i.sector,
                    c.position_factor           AS entry_position_factor,
                    a.final_score,
                    a.v_r_score,
                    a.hr_score,
                    a.synergy_score,
                    a.position_factor           AS current_position_factor,
                    a.evidence_count,
                    a.ci_lower,
                    a.ci_upper,
                    a.calculation_details,
                    a.assessment_date
                FROM {_fq("assessments")}  a
                JOIN {_fq("companies")}    c ON a.company_id = c.id
                JOIN {_fq("industries")}   i ON c.industry_id = i.id
                WHERE c.ticker = %s
                  AND c.is_deleted = FALSE
                  AND a.final_score IS NOT NULL
                ORDER BY a.created_at DESC
                LIMIT 1
            """

            cur.execute(sql, (ticker.upper(),))
            row = cur.fetchone()

            if row is None:
                logger.warning("portfolio_db_reader_not_found", ticker=ticker)
                return None

            view = self._row_to_view(row)
            logger.info("portfolio_db_reader_single_complete",
                        ticker=ticker, org_air=view.org_air if view else None)
            return view

        except Exception as e:
            logger.error("portfolio_db_reader_single_failed",
                         ticker=ticker, error=str(e))
            raise

        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()

    # ── Private ────────────────────────────────────────────────────────────────

    @staticmethod
    def _row_to_view(row: tuple) -> Optional[PortfolioCompanyView]:
        """
        Convert a Snowflake row tuple → PortfolioCompanyView.

        Row order must match the SELECT columns exactly:
          0  company_id
          1  ticker
          2  name
          3  sector
          4  entry_position_factor   (companies.position_factor — entry baseline)
          5  final_score             (= org_air)
          6  v_r_score
          7  hr_score
          8  synergy_score
          9  current_position_factor (assessments.position_factor)
          10 evidence_count
          11 ci_lower
          12 ci_upper
          13 calculation_details     (VARIANT/JSON — contains dimension_scores)
          14 assessment_date
        """
        try:
            (
                company_id, ticker, name, sector,
                entry_pf,
                final_score, vr_score, hr_score, synergy_score,
                current_pf,
                evidence_count, ci_lower, ci_upper,
                calculation_details_raw,
                assessment_date,
            ) = row

            org_air       = float(final_score or 0.0)
            entry_org_air = float(entry_pf or 0.0) * 100.0  # position_factor → score scale

            # Parse dimension_scores from calculation_details JSON
            dim_scores: Dict[str, float] = {}
            if calculation_details_raw:
                try:
                    details = (
                        calculation_details_raw
                        if isinstance(calculation_details_raw, dict)
                        else json.loads(calculation_details_raw)
                    )
                    raw_dims = details.get("dimension_scores", {})
                    for dim, val in raw_dims.items():
                        # val may be a float or a dict {"score": float, ...}
                        if isinstance(val, dict):
                            dim_scores[dim] = float(val.get("score", 0.0))
                        else:
                            dim_scores[dim] = float(val)
                except Exception:
                    pass   # dimension_scores unavailable — non-fatal

            return PortfolioCompanyView(
                company_id=str(company_id),
                ticker=str(ticker),
                name=str(name),
                sector=str(sector).lower().replace(" ", "_"),
                org_air=org_air,
                vr_score=float(vr_score or 0.0),
                hr_score=float(hr_score or 0.0),
                synergy_score=float(synergy_score or 0.0),
                dimension_scores=dim_scores,
                confidence_interval=(
                    float(ci_lower or max(0.0, org_air - 5)),
                    float(ci_upper or min(100.0, org_air + 5)),
                ),
                entry_org_air=entry_org_air,
                delta_since_entry=org_air - entry_org_air,
                evidence_count=int(evidence_count or 0),
            )

        except Exception as e:
            logger.warning("portfolio_db_reader_row_parse_failed",
                           error=str(e), row=str(row)[:200])
            return None


# ── Singleton ──────────────────────────────────────────────────────────────────

_reader: Optional[PortfolioDBReader] = None


def get_portfolio_db_reader() -> PortfolioDBReader:
    """Return the module-level singleton PortfolioDBReader."""
    global _reader
    if _reader is None:
        _reader = PortfolioDBReader()
    return _reader