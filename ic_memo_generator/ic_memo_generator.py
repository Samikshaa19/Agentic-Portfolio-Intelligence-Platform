"""
bonus/ic_memo_generator.py

BONUS: IC Memo Generator (+5 pts)

Generates a professional Word (.docx) Investment Committee memo for any
portfolio company by:
  1. Running ICOrchestrator.prepare_meeting() to build the full IC package
  2. Serialising the package to JSON
  3. Calling generate_ic_memo.js (Node/docx-js) to produce the Word file

Usage (CLI):
    python bonus/ic_memo_generator.py NVDA
    python bonus/ic_memo_generator.py NVDA --output /tmp/NVDA_ic_memo.docx
    python bonus/ic_memo_generator.py NVDA --assessment-type screening

Usage (import):
    from bonus.ic_memo_generator import generate_ic_memo_docx
    path = await generate_ic_memo_docx("NVDA")
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import tempfile
import argparse
import asyncio
import json
import os
import subprocess
import tempfile
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import structlog

from app.services.retrieval.hybrid import HybridRetriever
from app.services.workflows.ic_orchestrator import ICMeetingPackage, ICOrchestrator

logger = structlog.get_logger(__name__)

# Path to the Node.js docx generator (lives alongside this file's parent dir)
_SCRIPT_DIR = Path(__file__).parent
_JS_SCRIPT   = _SCRIPT_DIR.parent / "bonus" / "generate_ic_memo.js"

# Fallback: also look next to this file
if not _JS_SCRIPT.exists():
    _JS_SCRIPT = _SCRIPT_DIR / "generate_ic_memo.js"


# ── Serialiser ────────────────────────────────────────────────────────────────

def _serialise_package(pkg: ICMeetingPackage) -> dict:
    """
    Convert ICMeetingPackage to a JSON-serialisable dict.

    Handles dataclasses, enums, Decimal, and datetime objects
    that are not natively JSON serialisable.
    """
    def _convert(obj):
        if hasattr(obj, "__dataclass_fields__"):
            return {k: _convert(v) for k, v in asdict(obj).items()}
        if hasattr(obj, "value"):          # Enum
            return obj.value
        if hasattr(obj, "isoformat"):      # datetime / date
            return obj.isoformat()
        if hasattr(obj, "__float__"):      # Decimal
            return float(obj)
        if isinstance(obj, dict):
            return {k: _convert(v) for k, v in obj.items()}
        if isinstance(obj, (list, tuple)):
            return [_convert(i) for i in obj]
        return obj

    raw = {
        "company":                  _convert(pkg.company),
        "assessment":               _convert(pkg.assessment),
        "dimension_justifications": _convert(pkg.dimension_justifications),
        "executive_summary":        pkg.executive_summary,
        "key_strengths":            pkg.key_strengths,
        "key_risks":                pkg.key_risks,
        "recommendation":           pkg.recommendation,
        "generated_at":             pkg.generated_at,
        "total_evidence_count":     pkg.total_evidence_count,
        "avg_evidence_strength":    pkg.avg_evidence_strength,
        # Ticker convenience fields for the JS template
        "ticker":                   getattr(pkg.company, "ticker", ""),
        "company_name":             getattr(pkg.company, "name", ""),
    }
    return raw


# ── Core function ─────────────────────────────────────────────────────────────

async def generate_ic_memo_docx(
    ticker: str,
    assessment_type: str = "full",
    output_path: Optional[str] = None,
) -> str:
    """
    Generate a Word IC memo for a company.

    Args:
        ticker:          Company ticker, e.g. "NVDA".
        assessment_type: "full" | "screening" | "limited".
        output_path:     Where to write the .docx. Defaults to
                         /tmp/<ticker>_ic_memo_<timestamp>.docx

    Returns:
        Absolute path to the generated .docx file.

    Raises:
        ValueError:  Company not found in CS1.
        RuntimeError: Node.js docx generator failed.
    """
    logger.info("ic_memo_generate_started", ticker=ticker, assessment_type=assessment_type)

    # ── Step 1: Build IC package via orchestrator ─────────────────────────────
    retriever = HybridRetriever()
    orchestrator = ICOrchestrator(retriever=retriever)

    pkg = await orchestrator.prepare_meeting(ticker)
    logger.info("ic_package_ready", ticker=ticker,
                recommendation=pkg.recommendation,
                evidence_count=pkg.total_evidence_count)

    # ── Step 2: Serialise to temp JSON ────────────────────────────────────────
    data = _serialise_package(pkg)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False, prefix=f"{ticker}_ic_"
    ) as f:
        json.dump(data, f, indent=2, default=str)
        json_path = f.name

    # ── Step 3: Determine output path ─────────────────────────────────────────
    if output_path is None:
        
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        output_path = str(Path(tempfile.gettempdir()) / f"{ticker}_ic_memo_{ts}.docx")

    output_path = str(Path(output_path).resolve())

    # ── Step 4: Call Node.js generator ───────────────────────────────────────
    if not _JS_SCRIPT.exists():
        raise FileNotFoundError(
            f"JS generator not found at {_JS_SCRIPT}. "
            "Make sure generate_ic_memo.js is in the bonus/ directory."
        )

    logger.info("ic_memo_calling_js", js_script=str(_JS_SCRIPT),
                json_path=json_path, output_path=output_path)

    result = subprocess.run(
        ["node", str(_JS_SCRIPT), json_path, output_path],
        capture_output=True,
        text=True,
        timeout=60,
    )

    # Cleanup temp JSON
    try:
        os.unlink(json_path)
    except OSError:
        pass

    if result.returncode != 0:
        logger.error("ic_memo_js_failed", stderr=result.stderr)
        raise RuntimeError(
            f"IC memo generation failed (exit {result.returncode}):\n{result.stderr}"
        )

    logger.info("ic_memo_generated", output_path=output_path, ticker=ticker)
    return output_path


# ── Streamlit helper ──────────────────────────────────────────────────────────

def render_ic_memo_download_button(ticker: str) -> None:
    """
    Streamlit component: a button that generates an IC memo and
    offers it as a download — call this from the portfolio dashboard.

    Usage in portfolio_dashboard.py:
        from bonus.ic_memo_generator import render_ic_memo_download_button
        render_ic_memo_download_button(ticker)
    """
    import streamlit as st

    if st.button(f"📄 Generate IC Memo ({ticker})", use_container_width=True):
        with st.spinner(f"Generating IC memo for {ticker}..."):
            try:
                docx_path = asyncio.run(generate_ic_memo_docx(ticker))
                with open(docx_path, "rb") as f:
                    docx_bytes = f.read()
                st.download_button(
                    label="⬇️ Download IC Memo (.docx)",
                    data=docx_bytes,
                    file_name=f"{ticker}_ic_memo.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    use_container_width=True,
                )
                st.success(f"IC memo ready for {ticker}!")
            except Exception as e:
                st.error(f"Failed to generate memo: {e}")


# ── CLI ───────────────────────────────────────────────────────────────────────

async def _cli_main():
    parser = argparse.ArgumentParser(description="Generate IC Memo Word document")
    parser.add_argument("ticker", help="Company ticker e.g. NVDA")
    parser.add_argument("--output", "-o", default=None, help="Output .docx path")
    parser.add_argument(
        "--assessment-type", "-t",
        default="full",
        choices=["full", "screening", "limited"],
        help="Assessment type (default: full)",
    )
    args = parser.parse_args()

    print(f"Generating IC memo for {args.ticker} ({args.assessment_type})...")
    path = await generate_ic_memo_docx(
        ticker=args.ticker,
        assessment_type=args.assessment_type,
        output_path=args.output,
    )
    print(f"✓ IC memo written to: {path}")


if __name__ == "__main__":
    asyncio.run(_cli_main())