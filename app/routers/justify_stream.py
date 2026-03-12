"""
SSE Streaming for Scoring Justifications

Simple endpoint that streams justification generation in real-time.
Reuses existing justify logic but streams the LLM response.
"""

import json
from datetime import datetime
from typing import AsyncGenerator

from fastapi import APIRouter
from sse_starlette.sse import EventSourceResponse
from litellm import acompletion
import structlog

from app.routers.justify import JustifyRequest, _hybrid_retriever, _retriever
from app.services.generation.generator import _match_to_rubric
from app.services.justification.gap_analysis import _identify_gaps, _assess_strength
from app.services.justification.llm_orchestration import (
    _format_evidence,
    _format_gaps,
    JUSTIFICATION_PROMPT,
)
from app.services.llm.router import MODEL_ROUTING, TaskType

logger = structlog.get_logger()
router = APIRouter(tags=["Justification Streaming"])


async def stream_justification_generation(payload: JustifyRequest) -> AsyncGenerator[dict, None]:
    """
    Stream scoring justification generation in real-time.

    Steps:
    1. Retrieve evidence (send progress event)
    2. Match to rubric (send progress event)
    3. Stream LLM response token-by-token
    4. Send complete event
    """
    try:
        # Convert rubric_keywords to list if needed
        rubric_keywords = payload.rubric_keywords
        if isinstance(rubric_keywords, str):
            rubric_keywords = [kw.strip() for kw in rubric_keywords.split(",")]
        if not isinstance(rubric_keywords, list):
            rubric_keywords = []

        # Step 1: Evidence retrieval
        yield {
            "event": "progress",



            
            "data": json.dumps({
                "step": "retrieving_evidence",
                "message": "Searching for supporting evidence...",
                "timestamp": datetime.utcnow().isoformat()
            })
        }

        query = " ".join(rubric_keywords[:5]) if rubric_keywords else payload.dimension.replace("_", " ")

        import inspect
        _call = _retriever.retrieve(
            query=query,
            dimension=payload.dimension,
            score=payload.score,
            level_name=payload.level_name,
            keywords=rubric_keywords,
            k=payload.top_k,
            filter_metadata={"company_id": payload.company_id},
        )
        retrieved_docs = await _call if inspect.isawaitable(_call) else _call

        yield {
            "event": "progress",
            "data": json.dumps({
                "step": "evidence_retrieved",
                "message": f"Found {len(retrieved_docs)} evidence chunks",
                "docs_count": len(retrieved_docs),
                "timestamp": datetime.utcnow().isoformat()
            })
        }

        # Step 2: Match to rubric
        yield {
            "event": "progress",
            "data": json.dumps({
                "step": "matching_rubric",
                "message": "Matching evidence to rubric criteria...",
                "timestamp": datetime.utcnow().isoformat()
            })
        }

        cited_evidence = _match_to_rubric(
            retrieved_docs=retrieved_docs,
            rubric_keywords=rubric_keywords,
        )

        # Step 3: Gap analysis
        gaps = await _identify_gaps(payload.company_id, payload.dimension, payload.level, retrieved_docs)
        evidence_strength = _assess_strength(cited_evidence)

        yield {
            "event": "progress",
            "data": json.dumps({
                "step": "analysis_complete",
                "message": "Generating justification summary...",
                "evidence_count": len(cited_evidence),
                "gaps_count": len(gaps),
                "evidence_strength": evidence_strength,
                "timestamp": datetime.utcnow().isoformat()
            })
        }

        # Step 4: Build prompt
        evidence_text = _format_evidence(cited_evidence)
        gaps_text = _format_gaps(gaps)

        prompt = JUSTIFICATION_PROMPT.format(
            company_id=payload.company_id,
            dimension=payload.dimension.replace("_", " ").title(),
            score=payload.score,
            level=payload.level,
            level_name=payload.level_name,
            rubric_criteria=payload.rubric_criteria or "N/A",
            evidence_text=evidence_text,
            gaps_text=gaps_text,
        )

        # Step 5: Stream LLM response
        yield {
            "event": "llm_start",
            "data": json.dumps({
                "message": "Streaming justification summary...",
                "timestamp": datetime.utcnow().isoformat()
            })
        }

        config = MODEL_ROUTING[TaskType.JUSTIFICATION_GENERATION]
        models = [config.primary] + config.fallbacks

        full_text = ""
        success = False

        for model in models:
            try:
                response = await acompletion(
                    model=model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=config.temperature,
                    max_tokens=config.max_tokens,
                    stream=True,  # Enable streaming!
                )

                async for chunk in response:
                    if chunk.choices[0].delta.content:
                        token = chunk.choices[0].delta.content
                        full_text += token

                        yield {
                            "event": "token",
                            "data": json.dumps({
                                "token": token,
                                "accumulated": full_text,
                                "timestamp": datetime.utcnow().isoformat()
                            })
                        }

                logger.info("llm_stream_success", model=model, length=len(full_text))
                success = True
                break

            except Exception as e:
                logger.warning("llm_stream_failed", model=model, error=str(e))
                continue

        if not success:
            yield {
                "event": "error",
                "data": json.dumps({
                    "error": "All LLM models failed",
                    "timestamp": datetime.utcnow().isoformat()
                })
            }
            return

        # Step 6: Send completion with full result including evidence
        yield {
            "event": "complete",
            "data": json.dumps({
                "company_id": payload.company_id,
                "dimension": payload.dimension,
                "score": payload.score,
                "level": payload.level,
                "level_name": payload.level_name,
                "summary": full_text,
                "cited_evidence": [
                    {
                        "doc_id": e.doc_id,
                        "content": e.content,
                        "source": e.source,
                        "keywords_matched": e.keywords_matched,
                        "relevance_score": e.relevance_score,
                    }
                    for e in cited_evidence
                ],
                "gaps": gaps,
                "evidence_count": len(cited_evidence),
                "gaps_count": len(gaps),
                "evidence_strength": evidence_strength,
                "timestamp": datetime.utcnow().isoformat()
            })
        }

    except Exception as e:
        logger.error("justification_stream_error", error=str(e))
        yield {
            "event": "error",
            "data": json.dumps({
                "error": str(e),
                "timestamp": datetime.utcnow().isoformat()
            })
        }


@router.post(
    "/justify/stream",
    summary="Stream scoring justification generation",
    description=(
        "SSE streaming version of /justify endpoint. "
        "Streams progress updates and LLM tokens in real-time."
    ),
)
async def justify_stream(payload: JustifyRequest):
    """
    Stream justification generation with real-time progress.

    **Client Usage (JavaScript):**
    ```javascript
    const eventSource = new EventSource('/api/v1/justify/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            company_id: "JPM",
            dimension: "ai_governance",
            score: 75.5,
            level: 4,
            level_name: "Good",
            rubric_criteria: "...",
            rubric_keywords: ["policy", "ethics", "governance"],
            top_k: 15
        })
    });

    // Progress updates
    eventSource.addEventListener('progress', (e) => {
        const data = JSON.parse(e.data);
        console.log(`Step: ${data.step} - ${data.message}`);
    });

    // LLM tokens streaming in
    let fullText = '';
    eventSource.addEventListener('token', (e) => {
        const data = JSON.parse(e.data);
        fullText += data.token;
        document.getElementById('justification').textContent = fullText;
    });

    // Completion
    eventSource.addEventListener('complete', (e) => {
        const data = JSON.parse(e.data);
        console.log('Done!', data);
        eventSource.close();
    });
    ```

    **Events:**
    - `progress`: Evidence retrieval, rubric matching, gap analysis
    - `llm_start`: LLM generation starting
    - `token`: Each token from LLM (stream updates)
    - `complete`: Final result with full justification
    - `error`: Error occurred
    """
    return EventSourceResponse(stream_justification_generation(payload))
