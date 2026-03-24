# app/routers/documents.py
from pathlib import Path
from fastapi import APIRouter, Query, HTTPException, status, Request
from fastapi.responses import FileResponse, StreamingResponse
from uuid import UUID
from typing import List, Optional
import zipfile
import io
import re
import boto3
from botocore.exceptions import ClientError
import logging
from slowapi import Limiter
from slowapi.util import get_remote_address

# PDF generation imports
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from reportlab.lib.enums import TA_JUSTIFY
from io import BytesIO

from app.services import sec_edgar_service
from app.config import get_settings

router = APIRouter(prefix="/documents", tags=["Documents"])

BASE_SEC_DIR = Path("data/raw/sec").resolve()

logger = logging.getLogger(__name__)

limiter = Limiter(key_func=get_remote_address)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _accession_to_year_month(accession_number: str):
    """
    Extract (year, month) from a SEC accession number.

    Format: {CIK}-{YY}-{sequence}
    e.g. 0001045810-24-000029 → year=2024, month=None (month not in accession)

    Since month is not in the accession number we return only the year.
    month is always None — kept as a tuple for future extension.
    """
    match = re.match(r"^\d{10}-(\d{2})-\d{6}$", accession_number)
    if not match:
        return None, None
    yy = int(match.group(1))
    year = 2000 + yy if yy <= 29 else 1900 + yy
    return year, None


def _accession_year(s3_key: str) -> int:
    """
    Extract filing year from S3 key.
    S3 key: sec/{ticker}/{filing_type}/{accession_number}/full-submission.txt
    """
    parts = s3_key.split("/")
    if len(parts) < 4:
        return 0
    return _accession_to_year_month(parts[3])[0] or 0


def create_pdf_from_text(text_content: str, title: str = "SEC Filing") -> bytes:
    """Convert text content to a formatted PDF."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=72,
        leftMargin=72,
        topMargin=72,
        bottomMargin=18,
    )
    elements = []
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name='Justify',
        alignment=TA_JUSTIFY,
        fontSize=10,
        leading=12
    ))
    title_style = styles['Heading1']
    elements.append(Paragraph(title, title_style))
    elements.append(Spacer(1, 0.2 * inch))

    max_chunk_size = 50000
    if len(text_content) > max_chunk_size:
        chunks = [text_content[i:i + max_chunk_size]
                  for i in range(0, len(text_content), max_chunk_size)]
        for idx, chunk in enumerate(chunks):
            paragraphs = chunk.split('\n\n')
            for para_text in paragraphs:
                if para_text.strip():
                    cleaned_text = para_text.replace('\n', ' ').strip()
                    cleaned_text = cleaned_text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                    try:
                        elements.append(Paragraph(cleaned_text, styles['Justify']))
                        elements.append(Spacer(1, 0.1 * inch))
                    except Exception:
                        elements.append(Paragraph(f"[Content section {idx}]", styles['Normal']))
                        elements.append(Spacer(1, 0.1 * inch))
            if idx < len(chunks) - 1:
                elements.append(PageBreak())
    else:
        for para_text in text_content.split('\n\n')[:1000]:
            if para_text.strip():
                cleaned_text = para_text.replace('\n', ' ').strip()
                cleaned_text = cleaned_text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
                try:
                    elements.append(Paragraph(cleaned_text, styles['Justify']))
                    elements.append(Spacer(1, 0.1 * inch))
                except Exception:
                    continue

    try:
        doc.build(elements)
    except Exception as e:
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        doc.build([
            Paragraph("PDF Generation Error", styles['Heading1']),
            Spacer(1, 0.2 * inch),
            Paragraph(f"Could not generate PDF. Error: {str(e)}", styles['Normal']),
            Spacer(1, 0.2 * inch),
            Paragraph("Please use the .txt version.", styles['Normal'])
        ])
    buffer.seek(0)
    return buffer.read()


def _get_s3_client():
    """Initialize and return an S3 client."""
    settings = get_settings()
    try:
        session = boto3.session.Session(
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
        )
        return session.client("s3"), settings
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to initialize S3 client: {str(e)}")


def _add_file_to_zip(zip_file, s3_client, bucket, s3_key, ticker, include_pdf, files_added, pdfs_generated):
    """Download one S3 file and add it (plus optional PDF) to the ZIP."""
    try:
        response = s3_client.get_object(Bucket=bucket, Key=s3_key)
        file_content = response['Body'].read()
        zip_path = s3_key.replace(f"sec/{ticker}/", "")
        zip_file.writestr(zip_path, file_content)
        files_added += 1
        logger.info(f"Added to ZIP: {zip_path}")

        if include_pdf:
            try:
                text_content = file_content.decode('utf-8', errors='replace')
                pdf_zip_path = zip_path.replace('.txt', '.pdf')
                parts = s3_key.split('/')
                doc_title = f"{parts[-3]} - {parts[-2]}" if len(parts) >= 3 else "SEC Filing"
                pdf_content = create_pdf_from_text(text_content, doc_title)
                zip_file.writestr(pdf_zip_path, pdf_content)
                files_added += 1
                pdfs_generated += 1
            except Exception as pdf_err:
                logger.error(f"PDF generation failed for {s3_key}: {pdf_err}")
    except ClientError as e:
        logger.error(f"Failed to download {s3_key}: {str(e)}")
    except Exception as e:
        logger.error(f"Failed to process {s3_key}: {str(e)}")
    return files_added, pdfs_generated


# ── Existing endpoints ────────────────────────────────────────────────────────

@router.post("/sec-edgar/download", status_code=status.HTTP_200_OK)
@limiter.limit("10/hour")
async def download_sec_filings(
    request: Request,
    company_id: UUID = Query(...),
    ticker: Optional[str] = Query(None, min_length=1, max_length=10),
    cik: Optional[str] = Query(None, min_length=10, max_length=10),
    filing_types: List[str] = Query(default=["10-K", "10-Q", "8-K"]),
    after: str = Query(default="2020-01-01"),
    limit: int = Query(default=10, ge=1, le=50),
):
    """Download SEC filings for a company and store in S3 and Snowflake."""
    if not ticker and not cik:
        raise HTTPException(status_code=400, detail="Provide either ticker or cik")
    if ticker:
        ticker = ticker.upper()
    return sec_edgar_service.run_sec_download_for_company(
        company_id=company_id,
        ticker=ticker,
        cik=cik,
        filing_types=filing_types,
        limit=limit,
        after=after,
    )


@router.get("/file", response_class=FileResponse, status_code=status.HTTP_200_OK)
@limiter.limit("100/minute")
async def download_local_file(request: Request, path: str = Query(...)):
    """Download a local file (legacy endpoint)."""
    p = Path(path).resolve()
    if BASE_SEC_DIR not in p.parents and p != BASE_SEC_DIR:
        raise HTTPException(status_code=403, detail="Forbidden path")
    if not p.exists() or not p.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(path=str(p), filename=p.name, media_type="text/plain")


@router.get("/sec-edgar/download-zip", response_class=StreamingResponse)
@limiter.limit("10/hour")
async def download_filings_as_zip(
    request: Request,
    ticker: str = Query(..., min_length=1, max_length=10),
    filing_types: List[str] = Query(default=["10-K", "10-Q", "8-K"]),
    include_pdf: bool = Query(default=False),
):
    """
    Download ALL SEC filings for a ticker from S3 as a ZIP.
    Returns everything in S3 for that ticker — no date filtering.
    Use /sec-edgar/download-zip-by-keys for filtered downloads.
    """
    ticker = ticker.upper()
    s3_client, settings = _get_s3_client()
    logger.info(f"Creating full ZIP for {ticker}, filing_types={filing_types}")

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        files_added = 0
        pdfs_generated = 0
        for filing_type in filing_types:
            prefix = f"sec/{ticker}/{filing_type}/"
            try:
                paginator = s3_client.get_paginator('list_objects_v2')
                for page in paginator.paginate(Bucket=settings.S3_BUCKET, Prefix=prefix):
                    for obj in page.get('Contents', []):
                        if not obj['Key'].endswith('/'):
                            files_added, pdfs_generated = _add_file_to_zip(
                                zip_file, s3_client, settings.S3_BUCKET,
                                obj['Key'], ticker, include_pdf,
                                files_added, pdfs_generated
                            )
            except ClientError as e:
                logger.error(f"Failed to list objects for {filing_type}: {str(e)}")
                continue

        if files_added == 0:
            raise HTTPException(status_code=404, detail=f"No files found for ticker {ticker} in S3")
        logger.info(f"ZIP complete: {files_added} files, {pdfs_generated} PDFs")

    zip_buffer.seek(0)
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={ticker}_sec_filings.zip"}
    )


# ── NEW ENDPOINT 1: Download ZIP from specific S3 keys ────────────────────────

@router.get("/sec-edgar/download-zip-by-keys", response_class=StreamingResponse)
@limiter.limit("10/hour")
async def download_filings_by_keys(
    request: Request,
    ticker: str = Query(...),
    s3_keys: List[str] = Query(...),
    include_pdf: bool = Query(default=False),
):
    """
    Download a ZIP built from a specific list of S3 keys.
    Called after a DAG run to download only what was newly uploaded in that run.
    """
    ticker = ticker.upper()
    if not s3_keys:
        raise HTTPException(status_code=400, detail="No S3 keys provided")

    s3_client, settings = _get_s3_client()
    logger.info(f"Building ZIP for {ticker} from {len(s3_keys)} specific keys")

    zip_buffer = io.BytesIO()
    files_added = 0
    pdfs_generated = 0

    with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
        for s3_key in s3_keys:
            files_added, pdfs_generated = _add_file_to_zip(
                zip_file, s3_client, settings.S3_BUCKET,
                s3_key, ticker, include_pdf,
                files_added, pdfs_generated
            )

    if files_added == 0:
        raise HTTPException(
            status_code=404,
            detail="None of the requested S3 keys could be retrieved. They may not exist yet."
        )

    logger.info(f"ZIP by keys complete: {files_added} files, {pdfs_generated} PDFs")
    zip_buffer.seek(0)
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": f"attachment; filename={ticker}_new_filings.zip"}
    )


# ── NEW ENDPOINT 2: Check what's already downloaded in Snowflake ──────────────

@router.get("/sec-edgar/already-downloaded")
async def get_already_downloaded(
    ticker: str = Query(...),
    filing_types: List[str] = Query(default=["10-K"]),
):
    """
    Return all accession numbers already in Snowflake for this ticker.
    Used by the UI to show what's been downloaded vs what's new.
    """
    from app.services.snowflake import get_connection
    ticker = ticker.upper()

    try:
        conn = get_connection()
        cur = conn.cursor()
        placeholders = ",".join(["%s"] * len(filing_types))
        cur.execute(f"""
            SELECT accession_number, filing_type, filing_date
            FROM PE_ORGAIR.PUBLIC.DOCUMENTS
            WHERE UPPER(ticker) = UPPER(%s)
              AND filing_type IN ({placeholders})
            ORDER BY filing_date DESC
        """, (ticker, *filing_types))
        rows = cur.fetchall()
        cur.close()
        conn.close()

        return {
            "ticker": ticker,
            "count": len(rows),
            "downloaded": [
                {
                    "accession_number": row[0],
                    "filing_type": row[1],
                    "filing_date": str(row[2]) if row[2] else None,
                    "year": _accession_to_year_month(row[0])[0],
                }
                for row in rows
            ]
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))