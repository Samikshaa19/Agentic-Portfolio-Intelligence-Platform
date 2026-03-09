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
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

import structlog

from app.services.retrieval.hybrid import HybridRetriever

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class NoteType(str, Enum):
    INTERVIEW_TRANSCRIPT = "interview_transcript"
    MANAGEMENT_MEETING   = "management_meeting"
    SITE_VISIT           = "site_visit"
    DD_FINDING           = "dd_finding"
    DATA_ROOM_SUMMARY    = "data_room_summary"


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
    interviewee:        Optional[str]       = None
    interviewee_title:  Optional[str]       = None
    severity:           Optional[str]       = None          # for DD findings
    document_name:      Optional[str]       = None          # for data room
    key_findings:       List[str]           = field(default_factory=list)
    risk_flags:         List[str]           = field(default_factory=list)
    confidence:         float               = 1.0           # primary source
    created_at:         datetime            = field(
                            default_factory=lambda: datetime.now(timezone.utc)
                        )


# ---------------------------------------------------------------------------
# Collector
# ---------------------------------------------------------------------------

class AnalystNotesCollector:
    """
    Accepts analyst-written DD notes and indexes them into ChromaDB
    via the shared HybridRetriever instance.

    All methods return the generated note_id.
    """

    def __init__(self, retriever: HybridRetriever) -> None:
        self.retriever = retriever
        self.logger    = logger.bind(collector="analyst_notes")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _make_note_id(self, prefix: str, company_id: str) -> str:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        return f"{prefix}_{company_id}_{ts}"

    def _index(self, note: AnalystNote) -> None:
        """Build the ChromaDB doc dict and push it."""
        doc = {
            "doc_id":   note.note_id,
            "content":  note.content,
            "metadata": {
                "company_id":        note.company_id,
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
    # Public submission methods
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
        """Submit an interview transcript for indexing."""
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
        """Submit a due diligence finding for indexing."""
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
        """Submit a data room document summary for indexing."""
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
        """Submit management meeting notes for indexing."""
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
        """Submit site visit observations for indexing."""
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