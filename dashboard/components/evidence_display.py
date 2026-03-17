"""
Task 9.5 — Evidence Display Component (6 pts) [NEW]
File: dashboard/components/evidence_display.py

Streamlit component that renders CS4 ScoreJustification objects
as visual, colour-coded cards inside the portfolio dashboard.

Three public functions:
    render_evidence_card(justification)
        → renders one dimension as a self-contained card

    render_company_evidence_panel(company_id, justifications)
        → renders all 7 dimensions as tabs with a summary header

    render_evidence_summary_table(justifications)
        → renders a compact styled DataFrame — one row per dimension

No dependency on any CS5 agent files.
Depends only on: streamlit, pandas, and ScoreJustification from CS4.

Author: Member C
"""

import pandas as pd
import streamlit as st
from typing import Dict

# ---------------------------------------------------------------------------
# Import ScoreJustification from its real location in the codebase.
# The CS5 spec template says "from services.cs4_client import ScoreJustification"
# but in our actual project it lives in app/services/generation/generator.py.
# ---------------------------------------------------------------------------
from app.services.generation.generator import ScoreJustification


# ---------------------------------------------------------------------------
# Colour and label constants
# These match the CS5 spec exactly (pages 17-19).
# L1=red (Nascent) → L2=orange (Developing) → L3=yellow (Adequate)
# → L4=green (Good) → L5=teal (Excellent)
# ---------------------------------------------------------------------------

LEVEL_COLORS: Dict[int, str] = {
    1: "#ef4444",   # red     — Nascent
    2: "#f97316",   # orange  — Developing
    3: "#eab308",   # yellow  — Adequate
    4: "#22c55e",   # green   — Good
    5: "#14b8a6",   # teal    — Excellent
}

LEVEL_NAMES: Dict[int, str] = {
    1: "Nascent",
    2: "Developing",
    3: "Adequate",
    4: "Good",
    5: "Excellent",
}

# Colour for evidence_strength field
_STRENGTH_COLORS: Dict[str, str] = {
    "strong":   "#22c55e",
    "moderate": "#eab308",
    "weak":     "#ef4444",
}


# ---------------------------------------------------------------------------
# render_evidence_card
# ---------------------------------------------------------------------------

def render_evidence_card(justification: ScoreJustification) -> None:
    """
    Render a single dimension's justification as a visual card.

    Shows:
    - Dimension name as heading
    - Score badge colour-coded by level (L1–L5)
    - Numeric score
    - Evidence strength indicator (strong / moderate / weak)
    - Rubric summary text
    - Cited evidence items (up to 5) — each in a collapsible expander
    - Gaps identified section (shows as a warning block)

    Args:
        justification: A ScoreJustification dataclass instance from CS4.
                       Fields used: dimension, level, score, evidence_strength,
                       summary, cited_evidence, gaps.
    """
    # ── Resolve level colour and label ──────────────────────────────────────
    color      = LEVEL_COLORS.get(justification.level, "#6b7280")
    level_name = LEVEL_NAMES.get(justification.level, "Unknown")
    dim_label  = justification.dimension.replace("_", " ").title()

    # ── Header row: dimension name | level badge | numeric score ────────────
    with st.container():
        col1, col2, col3 = st.columns([4, 1, 1])

        with col1:
            st.markdown(f"### {dim_label}")

        with col2:
            # Level badge — coloured pill with level number and name
            st.markdown(
                f'<span style="background-color:{color};color:white;'
                f'padding:4px 12px;border-radius:12px;font-weight:bold;">'
                f'L{justification.level}</span>',
                unsafe_allow_html=True,
            )

        with col3:
            # Numeric score — bold
            st.markdown(f"**{justification.score:.1f}**")

        # ── Evidence strength indicator ──────────────────────────────────────
        strength       = justification.evidence_strength or "unknown"
        strength_color = _STRENGTH_COLORS.get(strength.lower(), "#6b7280")
        st.markdown(
            f"Evidence: "
            f"<span style='color:{strength_color}'>"
            f"**{strength.title()}**"
            f"</span>",
            unsafe_allow_html=True,
        )

        # ── Rubric summary ───────────────────────────────────────────────────
        if justification.summary:
            st.info(f"**Rubric Match:** {justification.summary}")

        # ── Supporting evidence items (from CS4 RAG) ─────────────────────────
        # cited_evidence is a List[CitedEvidence] with fields:
        #   doc_id, content, source, keywords_matched, relevance_score
        if justification.cited_evidence:
            st.markdown("**Supporting Evidence:**")
            for i, evidence in enumerate(justification.cited_evidence[:5], 1):
                # Each evidence item gets a collapsible expander
                label = (
                    f"[{getattr(evidence, 'source', 'Unknown source')}] "
                    f"{evidence.content[:50]}..."
                )
                with st.expander(label, expanded=False):
                    st.write(evidence.content)
                    conf = getattr(evidence, "relevance_score", None)
                    if conf is not None:
                        st.caption(f"Confidence: {conf:.0%}")
                    url = getattr(evidence, "source_url", None)
                    if url:
                        st.markdown(f"[Source]({url})")

        # ── Gaps identified ──────────────────────────────────────────────────
        # gaps is a List[str] — each string is one identified gap
        gaps = getattr(justification, "gaps", None) or getattr(justification, "gaps_identified", [])
        if gaps:
            st.warning("**Gaps Identified:**")
            for gap in gaps:
                st.markdown(f"- {gap}")

        st.divider()


# ---------------------------------------------------------------------------
# render_company_evidence_panel
# ---------------------------------------------------------------------------

def render_company_evidence_panel(
    company_id: str,
    justifications: Dict[str, ScoreJustification],
) -> None:
    """
    Render the full evidence panel for a company.

    Shows:
    - Header with company ticker
    - Four summary metric chips: Total Evidence, Avg Level, Strong Evidence, Dimensions
    - One tab per dimension — each tab calls render_evidence_card()

    Args:
        company_id:     Company ticker. e.g. "NVDA"
        justifications: Dict mapping dimension key → ScoreJustification.
                        e.g. {"data_infrastructure": ScoreJustification(...), ...}
                        May contain fewer than 7 dimensions if only some were generated.
    """
    st.header(f"Evidence Analysis: {company_id}")

    if not justifications:
        st.info("No justifications available for this company.")
        return

    # ── Summary metrics row ──────────────────────────────────────────────────
    total_evidence = sum(
        len(j.cited_evidence)
        for j in justifications.values()
    )
    avg_level = (
        sum(j.level for j in justifications.values()) / len(justifications)
        if justifications else 0
    )
    strong_count = sum(
        1 for j in justifications.values()
        if (j.evidence_strength or "").lower() == "strong"
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Evidence",  total_evidence)
    col2.metric("Avg Level",       f"L{avg_level:.1f}")
    col3.metric("Strong Evidence", f"{strong_count}/{7}")
    col4.metric("Dimensions",      len(justifications))

    # ── One tab per dimension ────────────────────────────────────────────────
    # Build human-readable tab names from the dimension keys
    dim_names = [
        d.replace("_", " ").title()
        for d in justifications.keys()
    ]
    tabs = st.tabs(dim_names)

    for tab, (dim, just) in zip(tabs, justifications.items()):
        with tab:
            render_evidence_card(just)


# ---------------------------------------------------------------------------
# render_evidence_summary_table
# ---------------------------------------------------------------------------

def render_evidence_summary_table(
    justifications: Dict[str, ScoreJustification],
) -> None:
    """
    Render a compact summary table of all dimensions.

    One row per dimension. Columns:
        Dimension | Score | Level | Evidence | Items | Gaps

    The Level column is colour-coded using background colours matching
    LEVEL_COLORS (L1=red, L2=orange, L3=yellow, L4=green, L5=teal).

    Args:
        justifications: Dict mapping dimension key → ScoreJustification.
    """
    if not justifications:
        st.info("No justification data to display.")
        return

    # Build the raw data list — one dict per dimension
    data = []
    for dim, just in justifications.items():
        data.append({
            "Dimension": dim.replace("_", " ").title(),
            "Score":     just.score,
            "Level":     f"L{just.level}",
            "Evidence":  (just.evidence_strength or "unknown").title(),
            "Items":     len(just.cited_evidence),
            "Gaps":      len(
                getattr(just, "gaps", None)
                or getattr(just, "gaps_identified", [])
                or []
            ),
        })

    df = pd.DataFrame(data)

    # Colour-code the Level column by its numeric value
    def color_level(val: str) -> str:
        """
        Takes a value from the Level column e.g. "L4".
        Returns a CSS background-color string for that cell.
        """
        try:
            level = int(val[1])   # "L4" → 4
        except (IndexError, ValueError):
            return ""
        hex_color = LEVEL_COLORS.get(level, "#ffffff")
        return f"background-color: {hex_color}; color: white;"

    styled = df.style.map(color_level, subset=["Level"])

    st.dataframe(
        styled,
        use_container_width=True,
        hide_index=True,
    )