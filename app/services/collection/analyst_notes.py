"""
app/services/collection/analyst_notes.py

OPTIMIZED VERSION:
- Reduced SEC chunks: 10 per dimension (not 20)
- Size filtering: 500-2000 chars
- Async methods for API compatibility
- Ready for API endpoint integration
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
from enum import Enum
import json

from app.services.retrieval.hybrid import HybridRetriever
from app.services.snowflake import get_connection
from app.config import get_settings
import structlog

logger = structlog.get_logger()

# Configuration
settings = get_settings()
_DB = settings.SNOWFLAKE_DATABASE
_SCH = settings.SNOWFLAKE_SCHEMA

# ✅ OPTIMIZED: Reduced from 20 to 10 chunks per dimension
MAX_CHUNKS_PER_DIMENSION = 10  # Was 20 - this reduces total SEC docs by 50%


class NoteType(str, Enum):
    """Types of analyst notes."""
    INTERVIEW_TRANSCRIPT = "interview_transcript"
    MANAGEMENT_MEETING = "management_meeting"
    DD_FINDING = "dd_finding"
    DATA_ROOM_SUMMARY = "data_room_summary"
    SEC_FILING = "sec_filing"
    LEADERSHIP_PROFILE = "leadership_profile"


@dataclass
class AnalystNote:
    """Analyst-generated evidence or loaded evidence."""
    note_id: str
    company_id: str
    note_type: NoteType
    title: str
    content: str
    dimension: str
    assessor: str
    
    # Interview metadata
    interviewee: Optional[str] = None
    interviewee_title: Optional[str] = None
    
    # DD metadata
    severity: Optional[str] = None
    document_name: Optional[str] = None
    
    # Quality
    confidence: float = 1.0
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


# Dimension to SEC filing type mapping
DIMENSION_FILING_MAP = {
    "data_infrastructure": ["10-K", "10-Q"],
    "ai_governance": ["10-K", "DEF 14A"],
    "technology_stack": ["10-K"],
    "talent": ["10-K"],
    "leadership": ["DEF 14A", "10-K"],
    "use_case_portfolio": ["10-K"],
    "culture": ["10-K"],
}


class AnalystNotesCollector:
    """
    Collects and indexes analyst notes and evidence.
    
    Two modes:
    1. Manual submissions - Analysts submit during DD
    2. Data loaders - Load pre-existing data from Snowflake
    """

    def __init__(self, retriever: HybridRetriever) -> None:
        self.retriever = retriever
        self.logger = logger.bind(collector="analyst_notes")

    def _make_note_id(self, prefix: str, company_id: str) -> str:
        """Generate unique note ID."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
        return f"{prefix}_{company_id}_{ts}"

    def _index(self, note: AnalystNote, ticker: str = "") -> None:
        """Index a note into ChromaDB."""
        doc = {
            "doc_id": note.note_id,
            "content": note.content,
            "metadata": {
                "company_id": note.company_id,
                "ticker": ticker,
                "source_type": note.note_type.value,
                "dimension": note.dimension,
                "confidence": note.confidence,
                "assessor": note.assessor,
                "interviewee": note.interviewee or "",
                "interviewee_title": note.interviewee_title or "",
                "severity": note.severity or "",
                "document_name": note.document_name or "",
                "created_at": note.created_at.isoformat(),
            },
        }
        self.retriever.index_documents([doc])
        self.logger.info(
            "note_indexed",
            note_id=note.note_id,
            note_type=note.note_type.value,
            dimension=note.dimension,
        )

    # ══════════════════════════════════════════════════════════════════════
    # MANUAL SUBMISSION METHODS (For Analyst DD Workflow)
    # ══════════════════════════════════════════════════════════════════════

    async def submit_interview(
        self,
        company_id: str,
        ticker: str,
        interviewee: str,
        interviewee_title: str,
        transcript: str,
        dimensions_discussed: List[str],
        assessor: str,
    ) -> str:
        """
        Submit interview transcript for indexing.
        
        Called by analysts during DD when they interview company executives.
        """
        note_id = self._make_note_id("interview", company_id)
        
        primary_dim = dimensions_discussed[0] if dimensions_discussed else "leadership"
        
        note = AnalystNote(
            note_id=note_id,
            company_id=company_id,
            note_type=NoteType.INTERVIEW_TRANSCRIPT,
            title=f"Interview: {interviewee_title}",
            content=f"Interview with {interviewee} ({interviewee_title})\n\n{transcript}",
            dimension=primary_dim,
            assessor=assessor,
            interviewee=interviewee,
            interviewee_title=interviewee_title,
            confidence=1.0,  # Primary source
        )
        
        self._index(note, ticker=ticker)
        return note_id

    async def submit_dd_finding(
        self,
        company_id: str,
        ticker: str,
        title: str,
        finding: str,
        dimension: str,
        severity: str,
        assessor: str,
    ) -> str:
        """
        Submit DD finding/red flag.
        
        Called by analysts to document gaps, risks, or concerns found during DD.
        """
        note_id = self._make_note_id("dd", company_id)
        
        note = AnalystNote(
            note_id=note_id,
            company_id=company_id,
            note_type=NoteType.DD_FINDING,
            title=title,
            content=f"{title}\n\n{finding}",
            dimension=dimension,
            assessor=assessor,
            severity=severity,
            confidence=1.0,
        )
        
        self._index(note, ticker=ticker)
        return note_id

    async def submit_data_room_summary(
        self,
        company_id: str,
        ticker: str,
        document_name: str,
        summary: str,
        dimension: str,
        assessor: str,
    ) -> str:
        """
        Submit data room document summary.
        
        Called by analysts to index summaries of data room documents reviewed during DD.
        """
        note_id = self._make_note_id("dataroom", company_id)
        
        note = AnalystNote(
            note_id=note_id,
            company_id=company_id,
            note_type=NoteType.DATA_ROOM_SUMMARY,
            title=f"Data Room: {document_name}",
            content=f"Data Room: {document_name}\n\n{summary}",
            dimension=dimension,
            assessor=assessor,
            document_name=document_name,
            confidence=1.0,
        )
        
        self._index(note, ticker=ticker)
        return note_id

    async def submit_management_meeting(
        self,
        company_id: str,
        ticker: str,
        title: str,
        notes: str,
        dimensions_discussed: List[str],
        assessor: str,
    ) -> str:
        """
        Submit management meeting notes.
        
        Called by analysts to document findings from management presentations/meetings.
        """
        note_id = self._make_note_id("mgmt", company_id)
        
        primary_dim = dimensions_discussed[0] if dimensions_discussed else "leadership"
        
        note = AnalystNote(
            note_id=note_id,
            company_id=company_id,
            note_type=NoteType.MANAGEMENT_MEETING,
            title=title,
            content=f"{title}\n\n{notes}",
            dimension=primary_dim,
            assessor=assessor,
            confidence=1.0,
        )
        
        self._index(note, ticker=ticker)
        return note_id

    # ══════════════════════════════════════════════════════════════════════
    # DATA LOADER METHODS (Load Pre-existing Data from Snowflake)
    # ══════════════════════════════════════════════════════════════════════

    def load_from_sec_filings(
        self,
        ticker: str,
        company_id: str,
        dimension: str,
        assessor: str,
    ) -> List[str]:
        """
        Load SEC filing chunks from Snowflake DOCUMENT_CHUNKS table.
        
        ✅ OPTIMIZED:
        - Reduced to 10 chunks per dimension (was 20)
        - Size filtered: 500-2000 chars
        - Most recent filings first
        
        Returns list of indexed note_ids.
        """
        filing_types = DIMENSION_FILING_MAP.get(dimension, ["10-K"])
        placeholders = ", ".join(["%s"] * len(filing_types))
        
        conn = get_connection()
        cur = conn.cursor()
        
        try:
            # ✅ ADDED SIZE FILTERING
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
                  AND LENGTH(dc.chunk_text) BETWEEN 500 AND 2000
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
            )
            return []
        
        note_ids = []
        for chunk_text, filing_type, filing_date, accession, section in rows:
            note_id = self._make_note_id("sec", company_id)
            filing_date_str = str(filing_date) if filing_date else "unknown"
            section_str = section or filing_type
            
            note = AnalystNote(
                note_id=note_id,
                company_id=company_id,
                note_type=NoteType.SEC_FILING,
                title=f"{filing_type} ({filing_date_str}) — {section_str}",
                content=f"Source: {filing_type} | Accession: {accession} | Section: {section_str} | Date: {filing_date_str}\n\n{chunk_text}",
                dimension=dimension,
                assessor=assessor,
                document_name=f"{ticker}_{filing_type}_{accession}",
                confidence=0.95,
            )
            self._index(note, ticker=ticker)
            note_ids.append(note_id)
        
        self.logger.info(
            "sec_filings_loaded",
            ticker=ticker,
            dimension=dimension,
            chunks_indexed=len(note_ids),
        )
        return note_ids

    def load_from_leadership_signals(
        self,
        ticker: str,
        company_id: str,
        assessor: str,
    ) -> List[str]:
        """
        Load leadership profiles from EXTERNAL_SIGNALS metadata.
        
        Extracts executive_details from the metadata JSON field.
        Returns list of indexed note_ids.
        """
        conn = get_connection()
        cur = conn.cursor()
        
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
            self.logger.warning("no_leadership_signals_found", ticker=ticker)
            return []
        
        raw_value, score, confidence, metadata_raw = row
        metadata: Dict[str, Any] = (
            json.loads(metadata_raw) if isinstance(metadata_raw, str) else (metadata_raw or {})
        )
        
        exec_details: List[Dict] = metadata.get("executive_details", [])
        if not exec_details:
            return []
        
        note_ids = []
        for exec_info in exec_details:
            name = exec_info.get("name", "Unknown Executive")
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
                note_id=note_id,
                company_id=company_id,
                note_type=NoteType.LEADERSHIP_PROFILE,
                title=f"Executive Profile: {name} — {title}",
                content=content,
                dimension="leadership",
                assessor=assessor,
                interviewee=name,
                interviewee_title=title,
                confidence=float(confidence) if confidence else 0.85,
            )
            self._index(note, ticker=ticker)
            note_ids.append(note_id)
        
        self.logger.info(
            "leadership_profiles_loaded",
            ticker=ticker,
            profiles_indexed=len(note_ids),
        )
        return note_ids