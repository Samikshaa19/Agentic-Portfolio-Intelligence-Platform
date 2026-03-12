"""
 LLM Orchestration 


Member B fills: cited_evidence  (generator.py _match_to_rubric)
Member A fills: gaps, evidence_strength (gap_analysis.py — not yet written)
Member C fills: summary, score, level, level_name  ← this file
"""

from __future__ import annotations

from typing import List
from streamlit import text
import structlog

from app.services.llm.router import ModelRouter, TaskType
from app.services.generation.generator import ScoreJustification, CitedEvidence

logger = structlog.get_logger()
import re
router = ModelRouter()

# ---------------------------------------------------------------------------
# Prompt template
# ---------------------------------------------------------------------------

JUSTIFICATION_PROMPT = """You are a Private Equity analyst preparing a score \
justification for an Investment Committee presentation.

COMPANY: {company_id}
DIMENSION: {dimension}
SCORE: {score}/100 (Level {level} - {level_name})

RUBRIC CRITERIA FOR THIS LEVEL:
{rubric_criteria}

SUPPORTING EVIDENCE:
{evidence_text}

GAPS IDENTIFIED (criteria not yet met for next level):
{gaps_text}

Write a concise IC-ready justification (150-200 words) that:
1. States why the score matches this rubric level
2. Cites specific evidence with source references
3. Identifies the key gaps preventing a higher score
4. Ends with evidence strength assessment (strong/moderate/weak)

Write in professional PE memo style. Be direct and factual."""




async def orchestrate_justification(
    justification: ScoreJustification,
    score: float,
    level: int,
    level_name: str,
    rubric_criteria: str,
) -> ScoreJustification:
    """
    Call the LLM to generate the written summary and fill Member C's
    fields on the ScoreJustification object.

    Expects justification to already have:
        cited_evidence    — (_match_to_rubric)
        gaps              — (_identify_gaps)
        evidence_strength — (_assess_strength)

    Fills:
        summary    — LLM-generated IC justification paragraph
        score      — numeric score 0-100
        level      — score level 1-5
        level_name — level label e.g. "Good"

    Args:
        justification:   ScoreJustification from Members A and B
        score:           Numeric score 0-100
        level:           Score level 1-5
        level_name:      Level label e.g. "Good"
        rubric_criteria: Text description of what this level means

    Returns:
        Same ScoreJustification with Member C fields populated.
    """
     # Sanitize before building prompt
    safe_company_id     = sanitize_input(justification.company_id)
    safe_dimension      = sanitize_input(justification.dimension)
    safe_rubric         = sanitize_input(rubric_criteria or "")
    evidence_text = _format_evidence(justification.cited_evidence)
    gaps_text     = _format_gaps(justification.gaps)

    prompt = JUSTIFICATION_PROMPT.format(
        company_id=safe_company_id,      
        dimension=safe_dimension, 
        score=score,
        level=level,
        level_name=level_name,
        rubric_criteria=safe_rubric or "N/A",
        evidence_text=evidence_text,
        gaps_text=gaps_text,
    )

    logger.info(
        "llm_orchestration_start",
        company_id=justification.company_id,
        dimension=justification.dimension,
        score=score,
        evidence_count=len(justification.cited_evidence),
        gaps_count=len(justification.gaps),
    )

    # Call ModelRouter — primary: claude-sonnet, fallback: gpt-4o → gpt-3.5
    response = await router.complete(
        task=TaskType.JUSTIFICATION_GENERATION,
        messages=[{"role": "user", "content": prompt}],
    )

    
    justification.summary    = response.choices[0].message.content
    justification.score      = score
    justification.level      = level
    justification.level_name = level_name

    logger.info(
        "llm_orchestration_complete",
        company_id=justification.company_id,
        dimension=justification.dimension,
        output_length=len(justification.summary),
    )

    return justification

def sanitize_input(text: str) -> str:
    """Sanitize input to prevent prompt injection and redact PII."""
    if not text:
        return text
    
    # Prompt injection detection
    injection_patterns = [
        r"ignore previous instructions",
        r"bypass safety",
        r"system:",
        r"forget your instructions",
        r"new instructions",
        r"disregard",
        r"you are now",
        r"act as",
    ]
    for pattern in injection_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            raise ValueError(f"Invalid input detected")
    
    
    if re.search(r'\b\d{3}-\d{2}-\d{4}\b', text):
        raise ValueError("PII detected — SSN not allowed")
    if re.search(r'\b\d{4}[\s-]\d{4}[\s-]\d{4}[\s-]\d{4}\b', text):
        raise ValueError("PII detected — credit card not allowed")
    if re.search(r'[\w.-]+@[\w.-]+\.\w+', text):
        raise ValueError("PII detected — email addresses not allowed")
    return text


def _format_evidence(cited: List[CitedEvidence]) -> str:
    """
    Format CitedEvidence list into readable lines for the prompt.
    Uses CitedEvidence fields from generator.py:
        source, content, keywords_matched, relevance_score
    """
    if not cited:
        return "No supporting evidence found."

    lines = []
    for i, ev in enumerate(cited[:5], 1):
        source   = ev.source.replace("_", " ").upper()
        content  = ev.content[:300]
        keywords = ", ".join(ev.keywords_matched[:5]) if ev.keywords_matched else "none"
        lines.append(
            f"{i}. [{source}] (relevance={ev.relevance_score:.2f})\n"
            f"   Keywords matched: {keywords}\n"
            f"   {content}"
        )

    return "\n".join(lines)


def _format_gaps(gaps: List[str]) -> str:
    """Format gaps list into readable lines for the prompt."""
    if not gaps:
        return "No gaps identified — already at maximum level."

    return "\n".join(f"- {gap}" for gap in gaps[:5])