"""
lp_letter_generator/lp_letter_generator.py

BONUS: LP Letter Generator (+5 pts) — Member C

────────────────────────────────────────────────────────────
WHAT THIS IS
────────────────────────────────────────────────────────────
A Limited Partner (LP) letter is a formal document that a
Private Equity fund sends to its investors (the LPs) to
update them on a portfolio company's performance and the
fund's investment recommendation (BUY / HOLD / PASS).

This module generates that letter as a PDF for any ticker
in the portfolio by pulling REAL data from CS1-CS4 - no
mock data, no hardcoding.

────────────────────────────────────────────────────────────
HOW IT WORKS (4 steps)
────────────────────────────────────────────────────────────
Step 1 - DATA COLLECTION
    Calls PortfolioDataService (Member B, Task 9.1) to get
    the company's Org-AI-R score, sector, and V^R score.
    Calls ICOrchestrator (CS4) to get the executive summary,
    key strengths, key risks, and recommendation.

Step 2 - PAYLOAD ASSEMBLY
    Merges all that data into a single clean dict so the
    PDF builder has one source of truth.

Step 3 - PDF GENERATION
    Uses fpdf2 (already in pyproject.toml - no new deps)
    to draw the letter: header, score table, narrative
    sections, dimension breakdown, closing signature.

Step 4 - RETURN PATH
    Returns the absolute path to the generated PDF so the
    caller can download it or pass it elsewhere.

────────────────────────────────────────────────────────────
USAGE
────────────────────────────────────────────────────────────
CLI:
    python lp_letter_generator/lp_letter_generator.py NVDA
    python lp_letter_generator/lp_letter_generator.py NVDA \\
        --fund-name "Growth Fund I" --output /tmp/lp.pdf

Import:
    from lp_letter_generator.lp_letter_generator import generate_lp_letter
    path = await generate_lp_letter("NVDA")

Streamlit (in dashboard/app.py):
    from lp_letter_generator.lp_letter_generator import render_lp_letter_download_button
    render_lp_letter_download_button(ticker)
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import structlog
from fpdf import FPDF

# Make repo root importable when run directly as a script
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.integration.portfolio_data_service import PortfolioDataService
from app.services.workflows.ic_orchestrator import ICOrchestrator
from app.services.retrieval.hybrid import HybridRetriever

logger = structlog.get_logger(__name__)

# ── Score -> colour mapping ────────────────────────────────────────────────────
# Used to colour-code scores in the PDF table.
# Green >= 70, Amber 50-69, Red < 50
def _score_colour(score: float) -> tuple[int, int, int]:
    if score >= 70:
        return (56, 142, 60)    # green
    elif score >= 50:
        return (255, 160, 0)    # amber
    return (211, 47, 47)        # red


def _rec_colour(rec: str) -> tuple[int, int, int]:
    return {"BUY": (56, 142, 60), "HOLD": (255, 160, 0), "PASS": (211, 47, 47)}.get(rec, (80, 80, 80))


# ── Step 1+2: Collect and assemble payload ────────────────────────────────────

async def _build_letter_payload(
    ticker:       str,
    fund_name:    str,
    fund_manager: str,
) -> dict:
    """
    Pull data from CS1-CS4 and assemble a single payload dict.

    This is the bridge between your existing pipeline and the PDF builder.
    Every field the PDF needs comes from here - no values are hardcoded.

    Returns:
        dict with all fields needed to render the letter.

    Raises:
        ValueError if the ticker isn't found in the portfolio.
    """
    svc = PortfolioDataService()

    # ── From Task 9.1 (Member B) ──────────────────────────────────────────────
    # get_company_view returns a PortfolioCompanyView with:
    #   .name, .sector, .org_air, .confidence_interval
    company_view = await svc.get_company_view(ticker)
    if company_view is None:
        raise ValueError(
            f"Ticker '{ticker}' not found in portfolio. "
            "Make sure it exists in CS1 and has been assessed."
        )

    # get_assessment returns a CompanyAssessment with:
    #   .vr_score, .hr_score, .dimension_scores, .assessment_type
    assessment = await svc.get_assessment(ticker)

    # get_dimension_scores returns a dict: {dimension_name: score}
    dim_scores = {}
    if assessment:
        dim_scores = await svc.get_dimension_scores(ticker) or {}

    # ── From CS4 ICOrchestrator ───────────────────────────────────────────────
    # prepare_meeting returns an ICMeetingPackage with:
    #   .recommendation ("BUY"/"HOLD"/"PASS")
    #   .executive_summary (2-3 sentence narrative)
    #   .key_strengths (list of strings)
    #   .key_risks (list of strings)
    #   .total_evidence_count, .avg_evidence_strength
    retriever    = HybridRetriever()
    orchestrator = ICOrchestrator(retriever=retriever)
    ic_pkg       = await orchestrator.prepare_meeting(ticker)

    return {
        # Fund metadata - shown in header and footer
        "fund_name":    fund_name,
        "fund_manager": fund_manager,
        "letter_date":  datetime.now(timezone.utc).strftime("%B %d, %Y"),

        # Company identity
        "ticker":       ticker,
        "company_name": company_view.name,
        "sector":       company_view.sector,

        # Top-line scores - shown in the scorecard table
        "org_air":   round(company_view.org_air, 1),
        "vr_score":  round(getattr(assessment, "vr_score", 0.0), 1),

        # Recommendation - BUY / HOLD / PASS
        "recommendation": ic_pkg.recommendation,

        # Narrative - written by ICOrchestrator via LLM
        "executive_summary": ic_pkg.executive_summary,
        "key_strengths":     ic_pkg.key_strengths,
        "key_risks":         ic_pkg.key_risks,

        # Per-dimension breakdown - 7 dimensions from CS3
        "dimension_scores": {
            k: round(float(v), 1)
            for k, v in dim_scores.items()
        },

        # Evidence metadata - shown in methodology footer
        "total_evidence_count":  ic_pkg.total_evidence_count,
        "avg_evidence_strength": ic_pkg.avg_evidence_strength,
    }


# ── Step 3: PDF builder ───────────────────────────────────────────────────────

# Human-readable names for the 7 Org-AI-R dimensions
_DIM_LABELS = {
    "leadership":          "Leadership & Governance",
    "culture":             "Culture & Talent",
    "technology_stack":    "Technology Stack",
    "talent":              "Talent & Skills",
    "data_infrastructure": "Data Infrastructure",
    "ai_governance":       "AI Governance",
    "market_position":     "Market Position",
}


class _LPLetterPDF(FPDF):
    """
    fpdf2 subclass that builds the LP letter.

    fpdf2 works like a canvas - you position elements on pages
    by setting fonts, colours, and calling cell()/multi_cell().
    Everything is drawn in the order you call it.
    """

    def __init__(self, data: dict):
        super().__init__()
        self.data = data
        self.set_auto_page_break(auto=True, margin=20)
        self.set_margins(left=20, top=20, right=20)

    # ── fpdf2 hooks called automatically ──────────────────────────────────────

    def header(self):
        """Runs at the top of every page."""
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(31, 56, 100)
        self.cell(0, 6, self.data["fund_name"].upper(), align="L")
        self.set_font("Helvetica", "", 8)
        self.set_text_color(120, 120, 120)
        self.cell(0, 6, f"CONFIDENTIAL - {self.data['letter_date']}", align="R")
        self.ln(4)
        self.set_draw_color(31, 56, 100)
        self.set_line_width(0.5)
        self.line(20, self.get_y(), 190, self.get_y())
        self.ln(6)

    def footer(self):
        """Runs at the bottom of every page."""
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, f"Page {self.page_no()} | {self.data['fund_name']} | Org-AI-R Platform", align="C")

    # ── Section helpers ────────────────────────────────────────────────────────

    def section_title(self, title: str):
        """Bold navy section heading with underline."""
        self.ln(4)
        self.set_font("Helvetica", "B", 12)
        self.set_text_color(31, 56, 100)
        self.cell(0, 8, title, ln=True)
        self.set_draw_color(31, 56, 100)
        self.set_line_width(0.3)
        self.line(20, self.get_y(), 190, self.get_y())
        self.ln(3)

    def body_text(self, text: str):
        """Regular paragraph text."""
        self.set_font("Helvetica", "", 10)
        self.set_text_color(40, 40, 40)
        self.multi_cell(0, 6, text)
        self.ln(2)

    def bullet_item(self, text: str):
        """Single bullet point."""
        self.set_font("Helvetica", "", 10)
        self.set_text_color(40, 40, 40)
        self.cell(6, 6, "-")
        self.multi_cell(0, 6, text)

    def score_bar(self, label: str, score: float, max_width: float = 80):
        """
        Draws one row of the score table:
            Label   [score]  [====------]

        The bar is drawn as two filled rectangles side by side -
        a coloured fill for the score and a grey background for the remainder.
        """
        r, g, b = _score_colour(score)
        fill_w = (score / 100) * max_width
        empty_w = max_width - fill_w

        self.set_font("Helvetica", "", 10)
        self.set_text_color(40, 40, 40)
        self.cell(65, 7, label)

        self.set_font("Helvetica", "B", 10)
        self.set_text_color(r, g, b)
        self.cell(18, 7, f"{score:.1f}", align="R")

        y = self.get_y()
        x = self.get_x() + 3
        self.set_fill_color(r, g, b)
        self.rect(x, y + 1, fill_w, 5, "F")

        self.set_fill_color(220, 220, 220)
        self.rect(x + fill_w, y + 1, empty_w, 5, "F")

        self.ln(8)
        self.set_text_color(40, 40, 40)

    # ── Page builder ───────────────────────────────────────────────────────────

    def build(self):
        """
        Assembles the full letter by calling sections in order.
        Think of this as the main() of the PDF - it controls layout.
        """
        self.add_page()
        self._subject_line()
        self._salutation()
        self._scorecard()
        self._executive_summary()
        self._strengths_and_risks()
        self._dimension_breakdown()
        self._methodology_note()
        self._closing()

    def _subject_line(self):
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(31, 56, 100)
        d = self.data
        self.multi_cell(
            0, 8,
            f"Re: {d['company_name']} ({d['ticker']}) - "
            f"AI Readiness Due Diligence Update",
        )
        self.ln(2)
        self.set_font("Helvetica", "", 10)
        self.set_text_color(80, 80, 80)
        self.cell(0, 6, f"Date: {d['letter_date']}", ln=True)
        self.ln(4)

    def _salutation(self):
        self.body_text("Dear Limited Partner,")
        d = self.data
        self.body_text(
            f"We are pleased to share our latest AI readiness assessment for "
            f"{d['company_name']} ({d['ticker']}), a portfolio company in the "
            f"{d['sector']} sector. This letter summarises our findings from the "
            f"Org-AI-R framework and our current investment recommendation."
        )

    def _scorecard(self):
        self.section_title("AI Readiness Scorecard")
        d = self.data

        self.score_bar("Org-AI-R Score (0-100)", d["org_air"])
        self.score_bar("V^R (Value Realisation) Score", d["vr_score"])

        self.ln(2)
        r, g, b = _rec_colour(d["recommendation"])
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(40, 40, 40)
        self.cell(55, 8, "Investment Recommendation:")
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(r, g, b)
        self.cell(40, 8, f"  {d['recommendation']}", ln=True)
        self.ln(3)

    def _executive_summary(self):
        self.section_title("Executive Summary")
        self.body_text(self.data["executive_summary"])

    def _strengths_and_risks(self):
        d = self.data

        self.section_title("Key Strengths")
        for s in (d["key_strengths"] or []):
            self.bullet_item(s)
        self.ln(3)

        self.section_title("Key Risks")
        for r in (d["key_risks"] or []):
            self.bullet_item(r)

    def _dimension_breakdown(self):
        if not self.data["dimension_scores"]:
            return
        self.section_title("Dimension Score Breakdown")
        for key, score in self.data["dimension_scores"].items():
            label = _DIM_LABELS.get(key, key.replace("_", " ").title())
            self.score_bar(label, score)

    def _methodology_note(self):
        self.section_title("Assessment Methodology")
        d = self.data
        self.body_text(
            f"This assessment is based on {d['total_evidence_count']} evidence points "
            f"collected across CS1-CS4 data pipelines (SEC filings, job signals, "
            f"leadership analysis, patent data, and digital presence signals). "
            f"Average evidence strength: {d['avg_evidence_strength']}."
        )

    def _closing(self):
        self.ln(6)
        self.body_text(
            "We remain committed to rigorous, data-driven portfolio oversight and "
            "welcome any questions regarding this assessment."
        )
        self.ln(4)
        self.body_text("Sincerely,")
        self.ln(2)
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(31, 56, 100)
        self.cell(0, 7, self.data["fund_manager"], ln=True)
        self.set_font("Helvetica", "", 10)
        self.set_text_color(80, 80, 80)
        self.cell(0, 6, self.data["fund_name"], ln=True)


# ── Step 4: Public API ─────────────────────────────────────────────────────────

async def generate_lp_letter(
    ticker:       str,
    fund_name:    str = "PE Org-AI-R Fund I",
    fund_manager: str = "Portfolio Management Team",
    output_path:  Optional[str] = None,
) -> str:
    """
    Generate a PDF LP update letter for a portfolio company.

    This is the main entry point - everything else in this file
    is a helper that this function orchestrates.

    Args:
        ticker:       Company ticker e.g. "NVDA".
        fund_name:    Fund name shown in the letter header.
        fund_manager: Signatory name in the closing.
        output_path:  Where to save the PDF. Defaults to
                      /tmp/<TICKER>_lp_letter_<timestamp>.pdf

    Returns:
        Absolute path to the generated PDF file as a string.

    Raises:
        ValueError: Ticker not in portfolio.
    """
    logger.info("lp_letter_started", ticker=ticker, fund_name=fund_name)

    payload = await _build_letter_payload(ticker, fund_name, fund_manager)
    logger.info("lp_letter_payload_ready", ticker=ticker,
                org_air=payload["org_air"], recommendation=payload["recommendation"])

    pdf = _LPLetterPDF(data=payload)
    pdf.build()

    if output_path is None:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        output_path = f"/tmp/{ticker}_lp_letter_{ts}.pdf"
    output_path = str(Path(output_path).resolve())

    pdf.output(output_path)
    logger.info("lp_letter_generated", output_path=output_path, ticker=ticker)
    return output_path


# ── Streamlit helper ──────────────────────────────────────────────────────────

def render_lp_letter_download_button(
    ticker:    str,
    fund_name: str = "PE Org-AI-R Fund I",
) -> None:
    """
    Drop-in Streamlit button: generates LP letter and offers download.

    Usage in dashboard/app.py:
        from lp_letter_generator.lp_letter_generator import render_lp_letter_download_button
        render_lp_letter_download_button(selected_ticker)
    """
    import streamlit as st

    if st.button(f"Generate LP Letter ({ticker})", use_container_width=True):
        with st.spinner(f"Generating LP letter for {ticker}..."):
            try:
                pdf_path = asyncio.run(generate_lp_letter(ticker, fund_name))
                with open(pdf_path, "rb") as f:
                    pdf_bytes = f.read()
                st.download_button(
                    label="Download LP Letter (.pdf)",
                    data=pdf_bytes,
                    file_name=f"{ticker}_lp_letter.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )
                st.success(f"LP letter ready for {ticker}!")
            except Exception as e:
                st.error(f"Failed to generate LP letter: {e}")


# ── CLI ───────────────────────────────────────────────────────────────────────

async def _cli_main():
    parser = argparse.ArgumentParser(description="Generate LP Update Letter (PDF)")
    parser.add_argument("ticker", help="Company ticker e.g. NVDA")
    parser.add_argument("--output", "-o", default=None, help="Output .pdf path")
    parser.add_argument("--fund-name",    "-f", default="PE Org-AI-R Fund I")
    parser.add_argument("--fund-manager", "-m", default="Portfolio Management Team")
    args = parser.parse_args()

    print(f"Generating LP letter for {args.ticker}...")
    path = await generate_lp_letter(
        ticker=args.ticker,
        fund_name=args.fund_name,
        fund_manager=args.fund_manager,
        output_path=args.output,
    )
    print(f"LP letter written to: {path}")


if __name__ == "__main__":
    asyncio.run(_cli_main())