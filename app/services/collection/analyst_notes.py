"""
Analyst Notes Collector

Indexes analyst-generated primary source evidence into ChromaDB.
No Snowflake, no HTTP calls — just formats the note and pushes to ChromaDB via the shared HybridRetriever instance.

Note types:
    - Interview transcripts (CTO, CDO, CFO)
    - Management meeting notes
    - Site visit observations
    - Due diligence findings
    - Data room document summaries

Real-data loaders:
    - load_from_sec_filings()      — pulls real chunks from Snowflake (10-K, DEF 14A, 8-K)
    - load_from_leadership_signals() — pulls real exec profiles from Snowflake external_signals
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional, Dict, Any

import structlog

from app.config import get_settings
from app.services.retrieval.hybrid import HybridRetriever
from app.services.snowflake import get_connection

logger = structlog.get_logger(__name__)

settings = get_settings()

_DB  = settings.SNOWFLAKE_DATABASE
_SCH = settings.SNOWFLAKE_SCHEMA


# ---------------------------------------------------------------------------
# Dimension → filing type mapping
# Controls which SEC filings are most relevant per dimension
# ---------------------------------------------------------------------------

DIMENSION_FILING_MAP: Dict[str, List[str]] = {
    "leadership":         ["DEF 14A", "8-K", "10-K"],
    "ai_governance":      ["DEF 14A", "10-K"],
    "data_infrastructure":["10-K", "10-Q"],
    "technology_stack":   ["10-K", "8-K"],
    "talent":             ["10-K", "DEF 14A"],
    "use_case_portfolio": ["10-K", "8-K", "10-Q"],
    "culture":            ["DEF 14A", "10-K"],
}

# Max chunks to pull per dimension to keep ChromaDB docs manageable
MAX_CHUNKS_PER_DIMENSION = 20


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class NoteType(str, Enum):
    INTERVIEW_TRANSCRIPT = "interview_transcript"
    MANAGEMENT_MEETING   = "management_meeting"
    SITE_VISIT           = "site_visit"
    DD_FINDING           = "dd_finding"
    DATA_ROOM_SUMMARY    = "data_room_summary"
    SEC_FILING           = "sec_filing"
    LEADERSHIP_PROFILE   = "leadership_profile"


# ---------------------------------------------------------------------------
# Dataclass
# ---------------------------------------------------------------------------

@dataclass
class AnalystNote:
    """Analyst-generated primary source evidence."""
    note_id:            str
    company_id:         str
    note_type:          NoteType
    title:              str
    content:            str
    dimension:          str
    assessor:           str
    interviewee:        Optional[str]   = None
    interviewee_title:  Optional[str]   = None
    severity:           Optional[str]   = None
    document_name:      Optional[str]   = None
    key_findings:       List[str]       = field(default_factory=list)
    risk_flags:         List[str]       = field(default_factory=list)
    confidence:         float           = 1.0
    created_at:         datetime        = field(
                            default_factory=lambda: datetime.now(timezone.utc)
                        )


# ---------------------------------------------------------------------------
# Collector
# ---------------------------------------------------------------------------

class AnalystNotesCollector:
    """
    Accepts analyst-written DD notes and indexes them into ChromaDB
    via the shared HybridRetriever instance.

    All submit_* methods return the generated note_id.
    Real-data loaders return List[str] of indexed note_ids.
    """

    def __init__(self, retriever: HybridRetriever) -> None:
        self.retriever = retriever
        self.logger    = logger.bind(collector="analyst_notes")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _make_note_id(self, prefix: str, company_id: str) -> str:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
        return f"{prefix}_{company_id}_{ts}"

    def _index(self, note: AnalystNote, ticker: str = "") -> None:
        """Build the ChromaDB doc dict and push it."""
        doc = {
            "doc_id":   note.note_id,
            "content":  note.content,
            "metadata": {
                "company_id":        note.company_id,
                "ticker":            ticker,
                "source_type":       note.note_type.value,
                "dimension":         note.dimension,
                "confidence":        note.confidence,
                "assessor":          note.assessor,
                "interviewee":       note.interviewee        or "",
                "interviewee_title": note.interviewee_title  or "",
                "severity":          note.severity           or "",
                "document_name":     note.document_name      or "",
                "created_at":        note.created_at.isoformat(),
            },
        }
        self.retriever.index_documents([doc])
        self.logger.info(
            "analyst_note_indexed",
            note_id=note.note_id,
            note_type=note.note_type.value,
            company_id=note.company_id,
            dimension=note.dimension,
        )

    # ------------------------------------------------------------------
    # Real-data loader: SEC filings from Snowflake
    # ------------------------------------------------------------------

    def load_from_sec_filings(
        self,
        ticker:     str,
        company_id: str,
        dimension:  str,
        assessor:   str,
    ) -> List[str]:
        """
        Pull real SEC filing chunks from Snowflake and index them into ChromaDB.

        Filing types chosen based on dimension (see DIMENSION_FILING_MAP).
        Returns list of indexed note_ids.
        """
        filing_types = DIMENSION_FILING_MAP.get(dimension, ["10-K"])
        placeholders = ", ".join(["%s"] * len(filing_types))

        conn = get_connection()
        cur  = conn.cursor()

        try:
            query = f"""
                SELECT
                    dc.chunk_text,
                    d.filing_type,
                    d.filing_date,
                    d.accession_number,
                    dc.section
                FROM {_DB}.{_SCH}.document_chunks dc
                JOIN {_DB}.{_SCH}.documents d
                    ON dc.document_id = d.id
                WHERE d.ticker = %s
                  AND d.filing_type IN ({placeholders})
                  AND dc.chunk_text IS NOT NULL
                  AND LENGTH(dc.chunk_text) > 100
                ORDER BY d.filing_date DESC, dc.chunk_index
                LIMIT %s
            """
            params = (ticker, *filing_types, MAX_CHUNKS_PER_DIMENSION)
            cur.execute(query, params)
            rows = cur.fetchall()

        finally:
            cur.close()
            conn.close()

        if not rows:
            self.logger.warning(
                "no_sec_chunks_found",
                ticker=ticker,
                dimension=dimension,
                filing_types=filing_types,
            )
            return []

        note_ids = []
        for chunk_text, filing_type, filing_date, accession, section in rows:
            note_id = self._make_note_id("sec", company_id)
            filing_date_str = str(filing_date) if filing_date else "unknown"
            section_str     = section or filing_type

            note = AnalystNote(
                note_id=       note_id,
                company_id=    company_id,
                note_type=     NoteType.SEC_FILING,
                title=         f"{filing_type} ({filing_date_str}) — {section_str}",
                content=       f"Source: {filing_type} | Accession: {accession} | Section: {section_str} | Date: {filing_date_str}\n\n{chunk_text}",
                dimension=     dimension,
                assessor=      assessor,
                document_name= f"{ticker}_{filing_type}_{accession}",
                confidence=    0.95,
            )
            self._index(note, ticker=ticker)
            note_ids.append(note_id)

        self.logger.info(
            "sec_filings_loaded",
            ticker=ticker,
            dimension=dimension,
            chunks_indexed=len(note_ids),
            filing_types=filing_types,
        )
        return note_ids

    # ------------------------------------------------------------------
    # Real-data loader: Leadership signals from Snowflake
    # ------------------------------------------------------------------

    def load_from_leadership_signals(
        self,
        ticker:     str,
        company_id: str,
        assessor:   str,
    ) -> List[str]:
        """
        Pull real executive profiles from Snowflake external_signals
        (category = leadership_signals or source = company_website)
        and index one ChromaDB doc per executive.

        Returns list of indexed note_ids.
        """
        conn = get_connection()
        cur  = conn.cursor()

        try:
            cur.execute(f"""
                SELECT raw_value, normalized_score, confidence, metadata
                FROM {_DB}.{_SCH}.external_signals
                WHERE company_id = %s
                  AND (
                      category = 'leadership_signals'
                      OR source = 'company_website'
                  )
                ORDER BY created_at DESC
                LIMIT 1
            """, (company_id,))
            row = cur.fetchone()

        finally:
            cur.close()
            conn.close()

        if not row:
            self.logger.warning(
                "no_leadership_signals_found",
                ticker=ticker,
                company_id=company_id,
            )
            return []

        raw_value, score, confidence, metadata_raw = row
        metadata: Dict[str, Any] = (
            json.loads(metadata_raw) if isinstance(metadata_raw, str) else (metadata_raw or {})
        )

        exec_details: List[Dict] = metadata.get("executive_details", [])
        if not exec_details:
            self.logger.warning(
                "no_executive_details_in_metadata",
                ticker=ticker,
            )
            return []

        note_ids = []
        for exec_info in exec_details:
            name  = exec_info.get("name", "Unknown Executive")
            title = exec_info.get("title", "")
            ai_score = exec_info.get("ai_score", 0.0)

            indicators = exec_info.get("indicators", [])
            indicator_lines = "\n".join(
                f"  - [{ind.get('type', '')}] {ind.get('evidence', '')}"
                for ind in indicators
                if ind.get("evidence")
            )

            content = (
                f"Executive: {name}\n"
                f"Title: {title}\n"
                f"AI Readiness Score: {ai_score:.2f}\n"
                f"Company: {ticker}\n"
                f"Overall Leadership Score: {score}\n\n"
                f"AI Indicators:\n{indicator_lines or 'None identified'}"
            )

            note_id = self._make_note_id("exec", company_id)
            note = AnalystNote(
                note_id=          note_id,
                company_id=       company_id,
                note_type=        NoteType.LEADERSHIP_PROFILE,
                title=            f"Executive Profile: {name} — {title}",
                content=          content,
                dimension=        "leadership",
                assessor=         assessor,
                interviewee=      name,
                interviewee_title=title,
                confidence=       float(confidence) if confidence else 0.85,
            )
            self._index(note, ticker=ticker)
            note_ids.append(note_id)

        self.logger.info(
            "leadership_profiles_loaded",
            ticker=ticker,
            executives_indexed=len(note_ids),
        )
        return note_ids

    # ------------------------------------------------------------------
    # Public submission methods (manual / mock notes)
    # ------------------------------------------------------------------

    def submit_interview(
        self,
        company_id:         str,
        interviewee:        str,
        interviewee_title:  str,
        transcript:         str,
        dimension:          str,
        assessor:           str,
    ) -> str:
        note_id = self._make_note_id("interview", company_id)
        note = AnalystNote(
            note_id=           note_id,
            company_id=        company_id,
            note_type=         NoteType.INTERVIEW_TRANSCRIPT,
            title=             f"Interview: {interviewee_title}",
            content=           f"Interview with {interviewee} ({interviewee_title})\n\n{transcript}",
            dimension=         dimension,
            assessor=          assessor,
            interviewee=       interviewee,
            interviewee_title= interviewee_title,
        )
        self._index(note)
        return note_id

    def submit_dd_finding(
        self,
        company_id: str,
        title:      str,
        finding:    str,
        dimension:  str,
        severity:   str,
        assessor:   str,
    ) -> str:
        note_id = self._make_note_id("dd", company_id)
        note = AnalystNote(
            note_id=    note_id,
            company_id= company_id,
            note_type=  NoteType.DD_FINDING,
            title=      title,
            content=    f"{title}\n\n{finding}",
            dimension=  dimension,
            assessor=   assessor,
            severity=   severity,
        )
        self._index(note)
        return note_id

    def submit_data_room_summary(
        self,
        company_id:     str,
        document_name:  str,
        summary:        str,
        dimension:      str,
        assessor:       str,
    ) -> str:
        note_id = self._make_note_id("dataroom", company_id)
        note = AnalystNote(
            note_id=       note_id,
            company_id=    company_id,
            note_type=     NoteType.DATA_ROOM_SUMMARY,
            title=         f"Data Room: {document_name}",
            content=       f"Data Room: {document_name}\n\n{summary}",
            dimension=     dimension,
            assessor=      assessor,
            document_name= document_name,
        )
        self._index(note)
        return note_id

    def submit_management_meeting(
        self,
        company_id: str,
        title:      str,
        notes:      str,
        dimension:  str,
        assessor:   str,
    ) -> str:
        note_id = self._make_note_id("mgmt", company_id)
        note = AnalystNote(
            note_id=    note_id,
            company_id= company_id,
            note_type=  NoteType.MANAGEMENT_MEETING,
            title=      title,
            content=    f"{title}\n\n{notes}",
            dimension=  dimension,
            assessor=   assessor,
        )
        self._index(note)
        return note_id

    def submit_site_visit(
        self,
        company_id:     str,
        title:          str,
        observations:   str,
        dimension:      str,
        assessor:       str,
    ) -> str:
        note_id = self._make_note_id("sitevisit", company_id)
        note = AnalystNote(
            note_id=    note_id,
            company_id= company_id,
            note_type=  NoteType.SITE_VISIT,
            title=      title,
            content=    f"{title}\n\n{observations}",
            dimension=  dimension,
            assessor=   assessor,
        )
        self._index(note)
        return note_id