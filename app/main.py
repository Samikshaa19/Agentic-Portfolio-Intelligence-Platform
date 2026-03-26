from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from starlette.responses import Response
from app.routers import due_diligence

# Import prometheus REGISTRY and metrics at module level to ensure proper registration
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST, REGISTRY
import observability.metrics  # This import registers all dd_* metrics to REGISTRY

# ── FIX: Disable LiteLLM background logging to prevent "Task was destroyed" warnings ──
import litellm
litellm.suppress_debug_info = True
litellm.set_verbose = False
# Disable async logging worker that causes cleanup issues
import os
os.environ["LITELLM_LOG"] = "INFO"  # Reduce verbosity

from app.routers import assessments, companies, dimension_scores, industries, health, documents, signal, scoring, search, justify, justify_stream, ic_prep, analyst_notes
from app.errors import (
    http_exception_handler,
    validation_exception_handler,
    unhandled_exception_handler,
    snowflake_exception_handler,
)

# Optional Snowflake error mapping
try:
    from snowflake.connector.errors import ProgrammingError, DatabaseError
except Exception:
    ProgrammingError = None
    DatabaseError = None


# Initialize rate limiter
limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="PE Org-AI-R Platform Team-2",
    description="AI Readiness Platform",
)

# Add rate limiter to app state
app.state.limiter = limiter


# Custom rate limit error handler
@app.exception_handler(RateLimitExceeded)
async def custom_rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={
            "error": "Rate limit exceeded",
            "message": "You have made too many requests. Please try again later.",
            "detail": str(exc.detail)
        }
    )


# Exception handlers
app.add_exception_handler(HTTPException, http_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

if ProgrammingError:
    app.add_exception_handler(ProgrammingError, snowflake_exception_handler)
if DatabaseError:
    app.add_exception_handler(DatabaseError, snowflake_exception_handler)


# Routers
app.include_router(health.router, prefix="/api/v1")
app.include_router(assessments.router, prefix="/api/v1")
app.include_router(companies.router, prefix="/api/v1")
app.include_router(dimension_scores.router, prefix="/api/v1")
app.include_router(industries.router, prefix="/api/v1")
app.include_router(documents.router, prefix="/api/v1")
app.include_router(signal.router, prefix="/api/v1")
app.include_router(scoring.router, prefix="/api/v1")
app.include_router(justify.router, prefix="/api/v1")
app.include_router(justify_stream.router, prefix="/api/v1")
app.include_router(search.router, prefix="/api/v1")
app.include_router(ic_prep.router, prefix="/api/v1")
app.include_router(analyst_notes.router, prefix="/api/v1")  
app.include_router(due_diligence.router, prefix="/api/v1")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup litellm tasks on shutdown to prevent 'Task was destroyed' warnings."""
    import asyncio
    # Cancel any pending litellm logging tasks
    tasks = [t for t in asyncio.all_tasks() if not t.done() and "litellm" in str(t)]
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)

@app.get("/")
def root():
    return {"message": "PE Org-AI-R Platform is running"}

@app.get("/metrics", include_in_schema=True)
def metrics() -> Response:
    return Response(content=generate_latest(REGISTRY), media_type=CONTENT_TYPE_LATEST)

@app.get("/metrics/debug", include_in_schema=True)
def metrics_debug():
    """Debug endpoint to show workflow metrics in JSON format."""
    output = generate_latest(REGISTRY).decode('utf-8')

    # Extract workflow metrics
    workflow_metrics = {}
    for line in output.split('\n'):
        if line.startswith('dd_workflows_') and not line.startswith('#'):
            parts = line.split()
            if len(parts) >= 2:
                metric_with_labels = parts[0]
                value = parts[1]
                workflow_metrics[metric_with_labels] = float(value)

    # Count total registrations
    all_dd_metrics = [line for line in output.split('\n')
                      if line.startswith('# HELP dd_')]

    return {
        "total_dd_metrics_registered": len(all_dd_metrics),
        "workflow_metrics": workflow_metrics,
        "workflow_metrics_count": len(workflow_metrics),
        "hint": "If workflow_metrics is empty, metrics haven't been incremented yet"
    }

@app.get("/health")
def health_check():
    return {"status": "ok"}
