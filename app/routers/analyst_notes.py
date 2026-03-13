"""
app/routers/analyst_notes.py

API endpoints for analyst note submissions during due diligence.
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from typing import List

from app.services.collection.analyst_notes import AnalystNotesCollector
from app.services.retrieval.hybrid import HybridRetriever
import structlog

logger = structlog.get_logger()

router = APIRouter(prefix="/analyst-notes", tags=["Analyst Notes"])

# Initialize collector
_retriever = HybridRetriever(persist_dir="./chroma_data")
_collector = AnalystNotesCollector(_retriever)


# ─── Request Models ─────────────────────────────────────────────────────────

class InterviewSubmission(BaseModel):
    """Interview transcript submission."""
    company_id: str
    ticker: str
    interviewee: str
    interviewee_title: str
    transcript: str
    dimensions_discussed: List[str]
    assessor: str


class DDFindingSubmission(BaseModel):
    """Due diligence finding submission."""
    company_id: str
    ticker: str
    title: str
    finding: str
    dimension: str
    severity: str  # "high", "medium", "low"
    assessor: str


class DataRoomSubmission(BaseModel):
    """Data room document summary submission."""
    company_id: str
    ticker: str
    document_name: str
    summary: str
    dimension: str
    assessor: str


class ManagementMeetingSubmission(BaseModel):
    """Management meeting notes submission."""
    company_id: str
    ticker: str
    title: str
    notes: str
    dimensions_discussed: List[str]
    assessor: str


# ─── Endpoints ──────────────────────────────────────────────────────────────

@router.post(
    "/interview",
    summary="Submit interview transcript",
    status_code=status.HTTP_201_CREATED,
)
async def submit_interview(submission: InterviewSubmission):
    """
    Submit an interview transcript from due diligence.
    
    Example:
        POST /api/v1/analyst-notes/interview
        {
            "company_id": "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0",
            "ticker": "JPM",
            "interviewee": "Jane Doe",
            "interviewee_title": "Chief Data Officer",
            "transcript": "We have invested heavily in data infrastructure...",
            "dimensions_discussed": ["data_infrastructure", "ai_governance"],
            "assessor": "analyst@firm.com"
        }
    """
    try:
        note_id = await _collector.submit_interview(
            company_id=submission.company_id,
            ticker=submission.ticker,
            interviewee=submission.interviewee,
            interviewee_title=submission.interviewee_title,
            transcript=submission.transcript,
            dimensions_discussed=submission.dimensions_discussed,
            assessor=submission.assessor,
        )
        
        logger.info(
            "interview_submitted",
            note_id=note_id,
            company_id=submission.company_id,
            interviewee=submission.interviewee,
        )
        
        return {
            "note_id": note_id,
            "status": "indexed",
            "confidence": 1.0,
            "message": f"Interview with {submission.interviewee} indexed successfully",
        }
        
    except Exception as e:
        logger.error("interview_submission_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index interview: {str(e)}",
        )


@router.post(
    "/dd-finding",
    summary="Submit DD finding",
    status_code=status.HTTP_201_CREATED,
)
async def submit_dd_finding(submission: DDFindingSubmission):
    """
    Submit a due diligence finding or red flag.
    
    Example:
        POST /api/v1/analyst-notes/dd-finding
        {
            "company_id": "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0",
            "ticker": "JPM",
            "title": "Data Quality Gap",
            "finding": "Only 60% of customer data has quality metrics tracked...",
            "dimension": "data_infrastructure",
            "severity": "medium",
            "assessor": "analyst@firm.com"
        }
    """
    try:
        note_id = await _collector.submit_dd_finding(
            company_id=submission.company_id,
            ticker=submission.ticker,
            title=submission.title,
            finding=submission.finding,
            dimension=submission.dimension,
            severity=submission.severity,
            assessor=submission.assessor,
        )
        
        logger.info(
            "dd_finding_submitted",
            note_id=note_id,
            company_id=submission.company_id,
            severity=submission.severity,
        )
        
        return {
            "note_id": note_id,
            "status": "indexed",
            "confidence": 1.0,
            "severity": submission.severity,
            "message": "DD finding indexed successfully",
        }
        
    except Exception as e:
        logger.error("dd_finding_submission_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index DD finding: {str(e)}",
        )


@router.post(
    "/data-room",
    summary="Submit data room document summary",
    status_code=status.HTTP_201_CREATED,
)
async def submit_data_room_summary(submission: DataRoomSubmission):
    """
    Submit a summary of a data room document.
    
    Example:
        POST /api/v1/analyst-notes/data-room
        {
            "company_id": "0c5c7684-48a4-4e3c-8e24-98c96a18f2f0",
            "ticker": "JPM",
            "document_name": "ML_Platform_Architecture_2024.pdf",
            "summary": "Document describes a hybrid cloud ML platform...",
            "dimension": "technology_stack",
            "assessor": "analyst@firm.com"
        }
    """
    try:
        note_id = await _collector.submit_data_room_summary(
            company_id=submission.company_id,
            ticker=submission.ticker,
            document_name=submission.document_name,
            summary=submission.summary,
            dimension=submission.dimension,
            assessor=submission.assessor,
        )
        
        logger.info(
            "data_room_submitted",
            note_id=note_id,
            company_id=submission.company_id,
            document=submission.document_name,
        )
        
        return {
            "note_id": note_id,
            "status": "indexed",
            "confidence": 1.0,
            "message": f"Data room document '{submission.document_name}' indexed successfully",
        }
        
    except Exception as e:
        logger.error("data_room_submission_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index data room summary: {str(e)}",
        )


@router.post(
    "/meeting",
    summary="Submit management meeting notes",
    status_code=status.HTTP_201_CREATED,
)
async def submit_meeting_notes(submission: ManagementMeetingSubmission):
    """
    Submit notes from a management meeting or presentation.
    """
    try:
        note_id = await _collector.submit_management_meeting(
            company_id=submission.company_id,
            ticker=submission.ticker,
            title=submission.title,
            notes=submission.notes,
            dimensions_discussed=submission.dimensions_discussed,
            assessor=submission.assessor,
        )
        
        logger.info(
            "meeting_notes_submitted",
            note_id=note_id,
            company_id=submission.company_id,
        )
        
        return {
            "note_id": note_id,
            "status": "indexed",
            "confidence": 1.0,
            "message": "Management meeting notes indexed successfully",
        }
        
    except Exception as e:
        logger.error("meeting_notes_submission_failed", error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to index meeting notes: {str(e)}",
        )


@router.get(
    "/company/{company_id}",
    summary="Get all analyst notes for a company",
)
async def get_analyst_notes(
    company_id: str,
    note_type: str = None,
    dimension: str = None,
):
    """
    Retrieve all analyst-submitted notes for a company.
    
    Filters:
    - note_type: Filter by type (interview_transcript, dd_finding, etc.)
    - dimension: Filter by dimension
    """
    try:
        # Analyst note types to include
        analyst_note_types = [
            "interview_transcript",
            "management_meeting",
            "dd_finding",
            "data_room_summary",
        ]

        # Simple query - just company_id, filter the rest in Python
        filter_dict = {"company_id": company_id}

        # Search ChromaDB
        results = _retriever._collection.get(
            where=filter_dict,
            include=["documents", "metadatas"],
            limit=500,  # Get more, filter in Python
        )

        # Filter results in Python
        notes = []
        for i, doc_id in enumerate(results["ids"]):
            metadata = results["metadatas"][i]
            source_type = metadata.get("source_type")

            # Filter by note_type if specified, otherwise only analyst notes
            if note_type:
                if source_type != note_type:
                    continue
            else:
                if source_type not in analyst_note_types:
                    continue

            # Filter by dimension if specified
            if dimension and metadata.get("dimension") != dimension:
                continue

            notes.append({
                "note_id": doc_id,
                "content": results["documents"][i],  # Full content
                "source_type": source_type,
                "dimension": metadata.get("dimension"),
                "assessor": metadata.get("assessor"),
                "interviewee": metadata.get("interviewee"),
                "severity": metadata.get("severity"),
                "created_at": metadata.get("created_at"),
                "confidence": metadata.get("confidence"),
            })

            # Limit to 100 results after filtering
            if len(notes) >= 100:
                break
        
        return {
            "company_id": company_id,
            "total_notes": len(notes),
            "notes": notes,
        }
        
    except Exception as e:
        logger.error("get_notes_failed", company_id=company_id, error=str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve analyst notes: {str(e)}",
        )