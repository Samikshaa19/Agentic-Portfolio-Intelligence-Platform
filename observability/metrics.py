"""
observability/metrics.py

Task 10.6 — Prometheus Metrics (5 pts)

Tracks what happens inside the agent workflow so the team can monitor it.

Think of it like a scoreboard:
    - How many workflows have run? (counter)
    - How long did each agent take? (histogram)
    - How many tokens did each agent use? (counter)
    - How many HITL approvals were triggered? (counter)
    - How many errors occurred? (counter)
    - How many CS1-CS4 client calls were made? (counter)
    - How many agents are currently running? (gauge)

Usage in specialists.py or supervisor.py:
    from observability.metrics import (
        record_agent_duration,
        record_tokens_used,
        record_workflow_complete,
        record_hitl_triggered,
        record_agent_error,
        record_cs_client_call,
    )

Expose metrics endpoint in FastAPI (app/main.py):
    from observability.metrics import metrics_endpoint
    app.add_route("/metrics", metrics_endpoint)

Dependencies (add to pyproject.toml):
    prometheus-client = ">=0.20"
"""

import time
from typing import Optional

from prometheus_client import (
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    CONTENT_TYPE_LATEST,
    REGISTRY,
)

# ─────────────────────────────────────────────────────────────────────────────
# Metric definitions
#
# Counter   — a number that only goes up (e.g. total workflows run)
# Histogram — tracks distribution of values (e.g. how long agents take)
# Gauge     — a number that can go up or down (e.g. active agents right now)
#
# Labels let you slice the data:
#   agent_name="sec_analyst" vs agent_name="scorer" etc.
# ─────────────────────────────────────────────────────────────────────────────

# ── Workflow counters ─────────────────────────────────────────────────────────

# Total workflows started
WORKFLOWS_STARTED = Counter(
    "dd_workflows_started_total",
    "Total number of due-diligence workflows started",
    ["assessment_type"],          # label: "full", "screening", "limited"
)

# Total workflows completed successfully
WORKFLOWS_COMPLETED = Counter(
    "dd_workflows_completed_total",
    "Total number of due-diligence workflows completed successfully",
    ["assessment_type"],
)

# Total workflows that failed (error set in state)
WORKFLOWS_FAILED = Counter(
    "dd_workflows_failed_total",
    "Total number of due-diligence workflows that failed",
    ["assessment_type"],
)

# ── Agent metrics ─────────────────────────────────────────────────────────────

# How long each agent took to run (in seconds)
AGENT_DURATION_SECONDS = Histogram(
    "dd_agent_duration_seconds",
    "Time taken by each specialist agent to complete its work",
    ["agent_name"],               # label: sec_analyst, scorer, evidence_agent, value_creator
    buckets=[0.5, 1, 2, 5, 10, 30, 60, 120],
)

# Total agent invocations — spec name (Task 10.6)
AGENT_INVOCATIONS = Counter(
    "dd_agent_invocations_total",
    "Total invocations of each specialist agent",
    ["agent_name", "status"],     # status: "success" | "error"
)

# How many agents are actively running right now — Gauge (Task 10.6)
ACTIVE_AGENTS = Gauge(
    "dd_active_agents",
    "Number of specialist agents currently executing",
    ["agent_name"],
)

# LLM tokens used per agent call
TOKENS_USED = Counter(
    "dd_tokens_used_total",
    "Total LLM tokens consumed across all agent calls",
    ["agent_name"],
)

# Agent errors
AGENT_ERRORS = Counter(
    "dd_agent_errors_total",
    "Total errors raised by specialist agents",
    ["agent_name"],
)

# ── MCP tool metrics ──────────────────────────────────────────────────────────

# MCP tool calls made
MCP_TOOL_CALLS = Counter(
    "dd_mcp_tool_calls_total",
    "Total MCP tool calls made by all agents",
    ["tool_name", "status"],      # tool_name: get_company, get_assessment, etc.
                                  # status: "success" | "error"
)

# MCP tool call duration
MCP_TOOL_DURATION_SECONDS = Histogram(
    "dd_mcp_tool_duration_seconds",
    "Time taken for each MCP tool call",
    ["tool_name"],
    buckets=[0.1, 0.25, 0.5, 1, 2, 5, 10],
)

# ── HITL metrics ──────────────────────────────────────────────────────────────

# HITL approvals triggered — spec name (Task 10.6)
HITL_APPROVALS = Counter(
    "dd_hitl_approvals_total",
    "Total number of Human-in-the-Loop approval requests triggered",
    ["reason", "decision"],       # reason: "high_score"|"low_score"|"high_ebitda"
                                  # decision: "approved"|"rejected"|"pending"
)

# Keep original names as aliases so nothing already using them breaks
HITL_TRIGGERED = Counter(
    "dd_hitl_triggered_total",
    "Total number of Human-in-the-Loop approvals triggered (legacy name)",
    ["reason_type"],              # label: "high_score", "low_score", "high_ebitda"
)

HITL_RESOLVED = Counter(
    "dd_hitl_resolved_total",
    "Total number of HITL approvals resolved (legacy name)",
    ["resolution"],               # label: "approved", "rejected"
)

# ── CS1-CS4 client call metrics — spec name (Task 10.6) ──────────────────────

CS_CLIENT_CALLS = Counter(
    "dd_cs_client_calls_total",
    "Total calls made to CS1-CS4 backend services",
    ["service", "endpoint", "status"],   # service: "cs1"|"cs2"|"cs3"|"cs4"
                                         # endpoint: e.g. "get_assessment"
                                         # status: "success"|"error"
)


# ─────────────────────────────────────────────────────────────────────────────
# Helper functions — call these from your agents
# ─────────────────────────────────────────────────────────────────────────────

def record_workflow_started(assessment_type: str = "full") -> None:
    """Call at the start of run_due_diligence()."""
    WORKFLOWS_STARTED.labels(assessment_type=assessment_type).inc()


def record_workflow_complete(assessment_type: str = "full") -> None:
    """Call when workflow reaches complete_node successfully."""
    WORKFLOWS_COMPLETED.labels(assessment_type=assessment_type).inc()


def record_workflow_failed(assessment_type: str = "full") -> None:
    """Call when workflow ends with state['error'] set."""
    WORKFLOWS_FAILED.labels(assessment_type=assessment_type).inc()


def record_agent_invocation(agent_name: str, status: str = "success") -> None:
    """
    Record a single agent invocation.

    Args:
        agent_name: "sec_analyst" | "scorer" | "evidence_agent" | "value_creator"
        status:     "success" | "error"

    Usage:
        record_agent_invocation("scorer", "success")
    """
    AGENT_INVOCATIONS.labels(agent_name=agent_name, status=status).inc()


def record_agent_duration(agent_name: str, duration_seconds: float) -> None:
    """
    Record how long an agent took.

    Usage:
        start = time.perf_counter()
        result = await sec_agent.analyze(state)
        record_agent_duration("sec_analyst", time.perf_counter() - start)
    """
    AGENT_DURATION_SECONDS.labels(agent_name=agent_name).observe(duration_seconds)


def record_tokens_used(agent_name: str, tokens: int) -> None:
    """
    Record LLM tokens consumed by an agent.

    Usage:
        record_tokens_used("scorer", response.usage.total_tokens)
    """
    TOKENS_USED.labels(agent_name=agent_name).inc(tokens)


def record_mcp_tool_call(
    tool_name: str,
    duration_seconds: Optional[float] = None,
    status: str = "success",
) -> None:
    """
    Record an MCP tool call and optionally its duration.

    Usage:
        start = time.perf_counter()
        result = await client.call_tool("get_assessment", {...})
        record_mcp_tool_call("get_assessment", time.perf_counter() - start)
    """
    MCP_TOOL_CALLS.labels(tool_name=tool_name, status=status).inc()
    if duration_seconds is not None:
        MCP_TOOL_DURATION_SECONDS.labels(tool_name=tool_name).observe(duration_seconds)


def record_hitl_triggered(reason_type: str = "high_score") -> None:
    """
    Record that the HITL gate was triggered (legacy helper, kept for compatibility).

    Args:
        reason_type: "high_score" | "low_score" | "high_ebitda"
    """
    HITL_TRIGGERED.labels(reason_type=reason_type).inc()
    # Also increment the spec-named counter
    HITL_APPROVALS.labels(reason=reason_type, decision="pending").inc()


def record_hitl_resolved(resolution: str = "approved") -> None:
    """
    Record how a HITL gate was resolved (legacy helper, kept for compatibility).

    Args:
        resolution: "approved" | "rejected"
    """
    HITL_RESOLVED.labels(resolution=resolution).inc()
    # Also increment the spec-named counter
    HITL_APPROVALS.labels(reason="unknown", decision=resolution).inc()


def record_hitl_approval(
    reason: str = "high_score",
    decision: str = "pending",
) -> None:
    """
    Record a HITL approval event using the spec-named counter.

    Args:
        reason:   "high_score" | "low_score" | "high_ebitda"
        decision: "pending" | "approved" | "rejected"

    Usage:
        record_hitl_approval("high_ebitda", "approved")
    """
    HITL_APPROVALS.labels(reason=reason, decision=decision).inc()


def record_cs_client_call(
    service: str,
    endpoint: str,
    status: str = "success",
) -> None:
    """
    Record a call to a CS1-CS4 backend service.

    Args:
        service:  "cs1" | "cs2" | "cs3" | "cs4"
        endpoint: e.g. "get_assessment", "get_evidence"
        status:   "success" | "error"

    Usage:
        record_cs_client_call("cs3", "get_assessment", "success")
    """
    CS_CLIENT_CALLS.labels(service=service, endpoint=endpoint, status=status).inc()


def record_agent_error(agent_name: str) -> None:
    """
    Record that an agent raised an exception.

    Usage:
        except Exception as e:
            record_agent_error("sec_analyst")
            ...
    """
    AGENT_ERRORS.labels(agent_name=agent_name).inc()
    AGENT_INVOCATIONS.labels(agent_name=agent_name, status="error").inc()


# ─────────────────────────────────────────────────────────────────────────────
# Context managers — automatically time agents and MCP tool calls
# ─────────────────────────────────────────────────────────────────────────────

class track_agent:
    """
    Async context manager that records agent duration, invocation count,
    active gauge, and errors automatically.

    Usage in supervisor node wrappers:

        async def sec_analyst_node(state):
            async with track_agent("sec_analyst"):
                return await sec_agent.analyze(state)
    """

    def __init__(self, agent_name: str):
        self.agent_name = agent_name
        self._start: float = 0.0

    async def __aenter__(self):
        self._start = time.perf_counter()
        ACTIVE_AGENTS.labels(agent_name=self.agent_name).inc()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        duration = time.perf_counter() - self._start
        ACTIVE_AGENTS.labels(agent_name=self.agent_name).dec()
        record_agent_duration(self.agent_name, duration)
        if exc_type is not None:
            record_agent_error(self.agent_name)
            AGENT_INVOCATIONS.labels(agent_name=self.agent_name, status="error").inc()
        else:
            AGENT_INVOCATIONS.labels(agent_name=self.agent_name, status="success").inc()
        return False  # don't suppress exceptions


class track_mcp_tool:
    """
    Async context manager that records MCP tool call duration and status
    automatically.

    Usage:
        async with track_mcp_tool("get_assessment"):
            result = await client.call_tool("get_assessment", {...})
    """

    def __init__(self, tool_name: str):
        self.tool_name = tool_name
        self._start: float = 0.0

    async def __aenter__(self):
        self._start = time.perf_counter()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        duration = time.perf_counter() - self._start
        status = "error" if exc_type is not None else "success"
        record_mcp_tool_call(self.tool_name, duration, status=status)
        return False


# ─────────────────────────────────────────────────────────────────────────────
# FastAPI endpoint — expose /metrics for Prometheus scraping
# ─────────────────────────────────────────────────────────────────────────────

async def metrics_endpoint(request) -> bytes:
    """
    ASGI-compatible endpoint that serves Prometheus metrics.

    Wire this into FastAPI in app/main.py:

        from observability.metrics import metrics_endpoint
        from starlette.responses import Response

        @app.get("/metrics")
        async def metrics(request: Request):
            data = await metrics_endpoint(request)
            return Response(content=data, media_type=CONTENT_TYPE_LATEST)
    """
    return generate_latest(REGISTRY)