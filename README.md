# PE Org-AI-R — Agentic Portfolio Intelligence

> **Case Study 5 — Capstone Submission**
> *"Claude, prepare the IC meeting for NVIDIA."*

**Authors:** Prachi Pradhan · Samiksha Gupta · Siddharth Shukla
**Course:** Big Data and Intelligent Analytics — Northeastern University, Spring 2026
**Instructor:** Sri Krishnamurthy, CFA — QuantUniversity

[![LangGraph](https://img.shields.io/badge/LangGraph-Multi--Agent-4A90D9)](https://github.com/langchain-ai/langgraph)
[![MCP](https://img.shields.io/badge/MCP-FastMCP-blueviolet)](https://github.com/jlowin/fastmcp)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![Snowflake](https://img.shields.io/badge/Snowflake-Database-29B5E8?logo=snowflake)](https://snowflake.com)
[![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit)](https://streamlit.io)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-RAG-orange)](https://docs.trychroma.com)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python)](https://python.org)
[![Prometheus](https://img.shields.io/badge/Prometheus-Metrics-E6522C?logo=prometheus)](https://prometheus.io)

---

## Table of Contents

- [What Is This?](#what-is-this)
- [Platform Background (CS1–CS4)](#platform-background-cs1cs4)
- [CS5: Agentic Intelligence Layer](#cs5-agentic-intelligence-layer)
  - [MCP Server](#mcp-server)
  - [LangGraph Agent Workflow](#langgraph-agent-workflow)
  - [Specialist Agents](#specialist-agents)
  - [Human-in-the-Loop Gate](#human-in-the-loop-gate)
  - [Mem0 Semantic Memory](#mem0-semantic-memory)
  - [Portfolio Data Service](#portfolio-data-service)
  - [Fund-AI-R Calculator](#fund-ai-r-calculator)
  - [Assessment History Tracking](#assessment-history-tracking)
  - [Portfolio Dashboard](#portfolio-dashboard)
  - [Prometheus Observability](#prometheus-observability)
- [Prerequisites](#prerequisites)
- [Installation & Setup](#installation--setup)
- [Running the Agentic Workflow](#running-the-agentic-workflow)
- [API Reference](#api-reference)
- [Target Companies](#target-companies)
- [Testing](#testing)
- [Deployment](#deployment)
- [Known Limitations](#known-limitations)
- [AI Tools Disclosure](#ai-tools-disclosure)
- [Team Contributions](#team-contributions)
- [Resources](#resources)

---

## What Is This?

PE Org-AI-R is a private equity AI readiness assessment platform. It quantifies the **Say-Do Gap** — the difference between what companies claim about AI in their public filings versus what their actual investment signals show.

CS5 is the capstone: it takes the scoring, evidence, and RAG infrastructure built across CS1–CS4 and wraps it in an **intelligent agent system**. An analyst can trigger a full autonomous due diligence workflow with a single command. The agents call the existing APIs as tools via the Model Context Protocol (MCP), orchestrate complex multi-step analysis through LangGraph, and produce IC-ready output — scores, justifications, gap analysis, and value creation plans — without any manual steps.

### Live Links

| Resource | URL |
|---|---|
| Application | http://100.49.44.155:8501/ |
| API Docs (Swagger) | http://100.49.44.155:8000/docs |
| Prometheus Metrics | http://100.49.44.155:8501/metrics |
| Codelab | https://codelabs-preview.appspot.com/?file_id=1TU5lXz4vgZA1rJR_MnE4FaFJMja0reY5qTQdJUWFg2Q/edit?tab=t.0#0 |
| Video Presentation | [Watch on SharePoint](https://northeastern-my.sharepoint.com/personal/gupta_samik_northeastern_edu/_layouts/15/stream.aspx?id=%2Fpersonal%2Fgupta%5Fsamik%5Fnortheastern%5Fedu%2FDocuments%2FRecordings%2FMeeting%20in%20Big%20Data%2D20260327%5F113929%2DMeeting%20Recording%2Emp4&referrer=StreamWebApp%2EWeb&referrerScenario=AddressBarCopied%2Eview%2Eb36c2c8b%2Db163%2D4b36%2D9e9d%2Dd467d9a36ff4&ct=1774628796186&or=Teams%2DHL&ga=1) |

---

## Platform Background (CS1–CS4)

CS5 is built on top of four prior case studies. Each contributes APIs and data that the agents call as MCP tools. No mock data — all agent tool calls hit real CS1–CS4 services.

```
CS1 — Platform Foundation
  Company service, Snowflake schema, Redis cache, assessment state machine, FastAPI

CS2 — Evidence Collection
  SEC EDGAR pipeline, job signals, patent signals, tech stack detection,
  leadership signals (LLM-extracted from company websites via Claude API)

CS3 — AI Scoring Engine
  V^R / H^R / Synergy / Org-AI-R calculators, rubric scorer (Levels 1–5),
  confidence intervals, Say Score gap analysis

CS4 — RAG & Search
  Hybrid ChromaDB + BM25 + RRF retrieval, HyDE query expansion,
  LLM-generated IC memos with cited evidence, nightly Airflow indexing DAG
```

### The Org-AI-R Formula

```
Org-AI-Rⱼ,ₜ = (1 − β) · [α · V^R_org,j(t) + (1 − α) · H^R_org,k(t)] + β · Synergy(V^R, H^R)
```

| Symbol | Value | Meaning |
|:---:|:---:|---|
| α | 0.60 | Idiosyncratic weight (company-specific) |
| β | 0.12 | Synergy weight |
| λ | 0.25 | CV penalty coefficient |
| δ | 0.15 | Position adjustment |

Scores are computed across **7 AI-readiness dimensions**: Data Infrastructure (25%), AI Governance (20%), Technology Stack (15%), Talent & Skills (15%), Leadership & Vision (10%), Use Case Portfolio (10%), Culture & Change (5%).

---

## CS5: Agentic Intelligence Layer

CS5 adds two new architectural layers on top of CS1–CS4:

```
╔══════════════════════════════════════════════════════════════════════╗
║  ORCHESTRATION LAYER  (Lab 10 — LangGraph)                          ║
║                                                                      ║
║   Supervisor ──► SEC Analyst ──► Scoring ──► Evidence ──► Value     ║
║        │                              │              │               ║
║        └──────────── HITL Gate ───────┘──────────────┘               ║
║                  (auto-approve in exercise mode)                     ║
╠══════════════════════════════════════════════════════════════════════╣
║  MCP SERVER  (Lab 9 — FastMCP)                                       ║
║                                                                      ║
║   8 Tools · 1 Resource · 4 Prompt Templates                         ║
║   Wraps CS1–CS4 APIs as structured agent-callable tools             ║
╠══════════════════════════════════════════════════════════════════════╣
║  INTEGRATION / SUPPORT  (Both Labs)                                  ║
║                                                                      ║
║   PortfolioDataService · HistoryTracker · Fund-AI-R · Metrics       ║
╠══════════════════════════════════════════════════════════════════════╣
║  CS1   CS2   CS3   CS4  — existing platform (background)            ║
╚══════════════════════════════════════════════════════════════════════╝
```

### CS5 File Map

```text
pe-org-air-platform/
│
├── mcp/
│   ├── server.py                    ← FastMCP server: tools, resource, prompts
│   └── server_test.py               ← Active test version (standalone)
│
├── agents/
│   ├── state.py                     ← DueDiligenceState TypedDict + build_initial_state()
│   ├── specialists.py               ← 4 specialist agent classes
│   ├── supervisor.py                ← Supervisor + HITL + graph wiring + dd_graph
│   └── memory.py                    ← Mem0 semantic memory (bonus)
│
├── observability/
│   └── metrics.py                   ← Prometheus counters, histograms, gauges
│
├── exercises/
│   └── agentic_due_diligence.py     ← Workflow entry point (Task 10.4)
│
├── dashboard/
│   └── components/
│       └── evidence_display.py      ← CS5 portfolio dashboard component
│
└── app/services/
    ├── integration/
    │   └── portfolio_data_service.py    ← Unified CS1–CS4 data gateway
    ├── analytics/
    │   └── fund_air.py                  ← Fund-AI-R portfolio calculator
    └── tracking/
        └── history_tracker.py           ← Assessment history store
```

---

### MCP Server

**File:** `mcp/server.py`

The MCP server exposes the entire CS1–CS4 platform as structured tools that any MCP-compatible agent can call — including the LangGraph specialists and Claude Desktop.

#### Tools (8 total)

| Tool | Calls Into | Description |
|---|:---:|---|
| `get_portfolio` | CS1 | All portfolio companies with scores and deltas |
| `get_company` | CS1 | Full view for one company by ticker |
| `get_assessment` | CS3 | Org-AI-R score + all dimension scores |
| `get_evidence` | CS2 | Signals filtered by company + dimension |
| `get_justification` | CS4 | RAG-powered dimension explanation with cited evidence |
| `project_ebitda_impact` | CS3+CS4 | EBITDA uplift: conservative / base / optimistic scenarios |
| `run_gap_analysis` | CS3+CS4 | Dimension gaps + ranked 100-day improvement plan |
| `get_portfolio_summary` | CS1 | Fund-AI-R metrics + concentration analysis |

#### Resource

| Resource | Description |
|---|---|
| `org_air_rubric` | Full Markdown rubric — all 7 dimensions at all 5 levels (1 = Foundational → 5 = Excellent) |

#### Prompt Templates

| Prompt | Purpose |
|---|---|
| `due_diligence` | Structured IC meeting preparation |
| `score_explanation` | Explain why a company received a given dimension score |
| `gap_analysis` | Value creation initiative recommendations |
| `investment_memo` | PE-style investment memo generation |

#### Starting the MCP Server

```bash
# Standalone — for Claude Desktop or testing (stdio transport)
python mcp/server.py

# The FastAPI backend must be running first:
poetry run uvicorn app.main:app --reload --port 8000
```

---

### LangGraph Agent Workflow

**Files:** `agents/state.py`, `agents/supervisor.py`, `agents/specialists.py`

The workflow uses the **supervisor-worker pattern**: a central `supervisor_node` reads the shared `DueDiligenceState` after every agent run and routes to whichever agent should run next. Each specialist fills in exactly one output field, then returns control to the supervisor.

#### Workflow Graph

```
[START]
   │
   ▼
supervisor_node  ◄────────────────────────────────────────┐
   │                                                       │
   ├── sec_analysis is None?     ──► sec_analyst_node ─────┤
   │                                 (calls get_evidence)  │
   │                                                       │
   ├── scoring_result is None?   ──► scorer_node ──────────┤
   │                                 (calls get_assessment) │
   │                                 may set requires_approval=True
   │                                       │
   │                                       ▼
   │                                 hitl_approval_node  ──┤
   │                                 (auto-approve in ex.) │
   │                                                       │
   ├── evidence_justifications    ──► evidence_node ────────┤
   │   is None?                       (calls get_justification)
   │                                                       │
   ├── value_creation_plan        ──► value_creator_node ──┤
   │   is None? (full only)           (calls project_ebitda_impact
   │                                   + run_gap_analysis)  │
   │                                  may trigger HITL      │
   │                                                       │
   └── all outputs filled?        ──► complete_node ──► [END]
                                       (stores to Mem0)
```

#### DueDiligenceState

The shared state object — a LangGraph TypedDict — carries all agent outputs and workflow control signals:

```python
class DueDiligenceState(TypedDict):
    # Inputs (set once at start)
    company_id:      str
    assessment_type: Literal["screening", "limited", "full"]
    requested_by:    str

    # Message bus — append-only audit trail across all agents
    messages: Annotated[List[AgentMessage], operator.add]

    # Agent outputs (None → filled as each agent runs)
    sec_analysis:             Optional[Dict[str, Any]]
    scoring_result:           Optional[Dict[str, Any]]
    evidence_justifications:  Optional[Dict[str, Any]]
    value_creation_plan:      Optional[Dict[str, Any]]

    # HITL control
    requires_approval: bool          # permanently True once triggered
    approval_reason:   Optional[str]
    approval_status:   Optional[Literal["pending", "approved", "rejected"]]

    # Mem0 flag — prevents re-injection on repeated supervisor passes
    mem0_recalled: Optional[bool]
```

#### Assessment Types

| Type | Agents That Run |
|---|---|
| `"full"` | SEC Analyst → Scoring → Evidence → Value Creation |
| `"limited"` | SEC Analyst → Scoring → Evidence |
| `"screening"` | SEC Analyst → Scoring only |

---

### Specialist Agents

**File:** `agents/specialists.py`

Each agent is a class with a single async method that calls MCP tools and returns a state update dict.

| Agent | Method | MCP Tools Called | Output Field |
|---|---|---|---|
| `SECAnalysisAgent` | `.analyze(state)` | `get_evidence` (SEC dimension) | `sec_analysis` |
| `ScoringAgent` | `.calculate(state)` | `get_assessment` | `scoring_result` + optional HITL |
| `EvidenceAgent` | `.justify(state)` | `get_justification` (per dimension) | `evidence_justifications` |
| `ValueCreationAgent` | `.plan(state)` | `project_ebitda_impact`, `run_gap_analysis` | `value_creation_plan` + optional HITL |

Each agent also appends an `AgentMessage` to `state["messages"]`, building a full audit trail.

---

### Human-in-the-Loop Gate

**File:** `agents/supervisor.py` → `hitl_approval_node`

HITL is triggered automatically by the scoring and value creation agents:

| Trigger Condition | Reason |
|---|---|
| `org_air > 85` | Score unusually high — warrants analyst review |
| `org_air < 40` | Score unusually low — potential data quality issue |
| `ebitda_projection > 5%` | Large projected impact requires sign-off |

Once `requires_approval = True`, the supervisor routes to `hitl_approval_node` before continuing. The flag is **permanent** — it stays `True` as a compliance audit record even after approval.

In exercise mode: auto-approves immediately with `approved_by = "exercise_auto_approve"`.
In production: the graph pauses at a LangGraph checkpoint and resumes on a Slack/email webhook.

---

### Mem0 Semantic Memory

**File:** `agents/memory.py`

Bonus feature. On the supervisor's first pass, it checks Mem0 for prior assessments of the same company and injects them as a `system` message into the state. This gives all subsequent agents historical context — trend data, prior gaps, past HITL events.

```python
# Injected as a system message on first supervisor pass:
{
    "role":       "system",
    "content":    "Prior assessments for NVDA: [org_air=88.2 on 2026-01-15, ...]",
    "agent_name": "mem0",
    "timestamp":  ...
}
```

After the workflow completes, `complete_node` stores the new findings back to Mem0 for future runs.

> Uses in-memory backend in exercise mode. Install `mem0ai` for persistent cross-session storage.

---

### Portfolio Data Service

**File:** `app/services/integration/portfolio_data_service.py`

A unified data gateway that MCP tools call internally. Instead of each tool directly hitting CS1/CS2/CS3/CS4 endpoints, they go through `PortfolioDataService`, which handles auth, caching, and response normalisation.

```python
service = get_portfolio_data_service()

await service.get_portfolio_view(fund_id="default")
await service.get_company_view("NVDA")
await service.get_assessment("NVDA")
await service.get_evidence("NVDA", dimension="ai_governance")
await service.get_justification("NVDA", "data_infrastructure")
await service.get_dimension_scores("NVDA")
```

---

### Fund-AI-R Calculator

**File:** `app/services/analytics/fund_air.py`

Computes portfolio-level AI readiness — a fund-wide composite of individual company Org-AI-R scores, weighted by portfolio allocation, with concentration risk metrics.

Accessible via the `get_portfolio_summary` MCP tool or directly:

```

```

---

### Assessment History Tracking

**File:** `app/services/tracking/history_tracker.py`

Stores every completed workflow run so analysts can track how a company's Org-AI-R score evolves over time. Used by `complete_node` to persist findings, by the portfolio dashboard for trend charts, and by Mem0 context injection.

---

### Portfolio Dashboard

**File:** `dashboard/components/evidence_display.py`

CS5 adds a Streamlit portfolio dashboard component that surfaces:

- Portfolio-level Fund-AI-R score and per-company breakdown
- Score delta since entry for each holding
- Evidence signal counts per dimension
- Live Prometheus charts: agent throughput, tool latency, HITL frequency

---

### Prometheus Observability

**File:** `observability/metrics.py`

Full instrumentation over the agent workflow, exposed at `GET /metrics`.

#### Metrics Reference

| Metric | Type | Labels | What It Measures |
|---|---|---|---|
| `dd_workflows_started_total` | Counter | `assessment_type` | Workflows triggered |
| `dd_workflows_completed_total` | Counter | `assessment_type` | Successful completions |
| `dd_workflows_failed_total` | Counter | `assessment_type` | Failed runs |
| `dd_agent_duration_seconds` | Histogram | `agent_name` | Per-agent wall-clock time |
| `dd_agent_invocations_total` | Counter | `agent_name`, `status` | Agent call counts |
| `dd_active_agents` | Gauge | `agent_name` | Agents currently executing |
| `dd_tokens_used_total` | Counter | `agent_name` | LLM token consumption |
| `dd_mcp_tool_calls_total` | Counter | `tool_name`, `status` | MCP tool call volume |
| `dd_mcp_tool_duration_seconds` | Histogram | `tool_name` | MCP tool latency |
| `dd_hitl_approvals_total` | Counter | `reason`, `decision` | HITL events by trigger type |
| `dd_agent_errors_total` | Counter | `agent_name` | Agent-level error counts |

The `track_agent` async context manager handles metric recording automatically:

```python
async def sec_analyst_node(state):
    async with track_agent("sec_analyst"):
        return await sec_agent.analyze(state)
```

---

## Prerequisites

- Python 3.11–3.13
- Docker & Docker Compose 2.0+
- Snowflake account (warehouse, database, schema)
- Redis (local Docker or managed)
- AWS account (S3 bucket + IAM credentials)
- Anthropic API key
- OpenAI API key (optional LiteLLM fallback)

---

## Installation & Setup

### 1. Clone & Install

```bash
git clone <repository-url>
cd pe-org-air-platform
poetry install
playwright install chromium
```

### 2. Configure Environment

```bash
cp .env.example .env
```

```env
# ── Snowflake ──────────────────────────────────────────────────────────
SNOWFLAKE_ACCOUNT=your_account_identifier
SNOWFLAKE_USER=your_username
SNOWFLAKE_PASSWORD=your_password
SNOWFLAKE_DATABASE=PE_ORGAIR
SNOWFLAKE_SCHEMA=PUBLIC
SNOWFLAKE_WAREHOUSE=COMPUTE_WH

# ── Redis ──────────────────────────────────────────────────────────────
REDIS_HOST=redis
REDIS_PORT=6379

# ── AWS S3 ─────────────────────────────────────────────────────────────
AWS_ACCESS_KEY_ID=your_access_key_id
AWS_SECRET_ACCESS_KEY=your_secret_access_key
AWS_REGION=us-east-1
S3_BUCKET=your_s3_bucket_name

# ── LLM ────────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY=your_anthropic_api_key
OPENAI_API_KEY=your_openai_api_key
CLAUDE_MODEL=claude-haiku-4-5-20251001

# ── Airflow ────────────────────────────────────────────────────────────
AIRFLOW_API_BASE=http://localhost:8080/api/v1
CS2_API_BASE=http://host.docker.internal:8000/api/v1
CS4_CHROMA_DIR=/opt/airflow/chroma_db
```

### 3. Start Infrastructure

```bash
# Redis
docker run -d --name pe_orgair_redis -p 6379:6379 redis:alpine

# FastAPI backend
poetry run uvicorn app.main:app --reload --port 8000
```

### 4. Populate ChromaDB

Required for RAG-based justifications used by the Evidence Agent:

```bash
poetry run python scripts/populate_chromadb.py
```

### 5. Start the MCP Server

```bash
# Must be running before agents invoke any tools
python mcp/server.py
```

### 6. Start the Streamlit UI

```bash
poetry run streamlit run streamlit_ui/home.py
# http://localhost:8501
```

### 7. (Optional) Start Airflow

```bash
cd airflow
docker compose -f docker-compose-airflow.yml up -d
# UI: http://localhost:8080  (admin / admin123)
# Enable: evidence_indexing_nightly DAG
```

---

## Running the Agentic Workflow

### Prerequisites Checklist

```
✓  FastAPI backend    →  http://localhost:8000
✓  MCP server         →  port 3000 (or stdio)
✓  Redis              →  localhost:6379
✓  ChromaDB populated →  scripts/populate_chromadb.py
```

### Run the Full Due Diligence Workflow

```bash
poetry run python exercises/agentic_due_diligence.py
```

Expected output (NVIDIA, full assessment):

```
============================================================
PE Org-AI-R: Agentic Due Diligence
============================================================

Org-AI-R: 92.1
HITL Required: True
Status: approved

All data came from CS1-CS4 via MCP tools.
```

### Use as a Library

```python
from exercises.agentic_due_diligence import run_due_diligence

result = await run_due_diligence("JPM", assessment_type="full")

# Key outputs
result["scoring_result"]["org_air"]          # Final Org-AI-R score
result["scoring_result"]["vr_score"]          # V^R (idiosyncratic)
result["scoring_result"]["hr_score"]          # H^R (systematic)
result["evidence_justifications"]             # Per-dimension RAG justifications
result["value_creation_plan"]["initiatives"]  # Gap + 100-day plan
result["requires_approval"]                   # HITL flag
result["messages"]                            # Full agent audit trail
```

### Assess Multiple Companies

```python
import asyncio
from exercises.agentic_due_diligence import run_due_diligence

async def batch():
    for ticker in ["NVDA", "JPM", "GS", "WMT"]:
        result = await run_due_diligence(ticker, "screening")
        score = result["scoring_result"]["org_air"]
        print(f"{ticker}: {score:.1f}")

asyncio.run(batch())
```

---

## API Reference

Swagger docs: `http://localhost:8000/docs`

### CS5 Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/due-diligence` | Trigger agentic DD workflow via HTTP |
| `GET` | `/api/v1/fund-air/{fund_id}` | Fund-AI-R portfolio score |
| `GET` | `/metrics` | Prometheus scrape endpoint |

### CS4 RAG Endpoints (called by agents via MCP)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/v1/justify` | RAG score justification with cited evidence |
| `POST` | `/api/v1/rag/ic-prep` | Full IC meeting package across all dimensions |
| `GET` | `/api/v1/search` | Hybrid evidence search (ChromaDB + BM25 + RRF) |

### CS1–CS3 Core Endpoints (called by MCP tools)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/v1/companies/{id}` | Company metadata |
| `GET` | `/api/v1/portfolios/{id}/companies` | Portfolio company list |
| `GET` | `/api/v2/assessments/{id}` | Org-AI-R score + dimension breakdown |
| `GET` | `/api/v1/evidence/{id}` | Collected signals |
| `GET` | `/api/v1/gap-analysis` | Gap analysis + 100-day plan |

---

## Target Companies

| Sector | Ticker | Company |
|---|:---:|---|
| Technology | NVDA | NVIDIA Corporation |
| Financial | JPM | JPMorgan Chase |
| Financial | GS | Goldman Sachs |
| Healthcare | UNH | UnitedHealth Group |
| Healthcare | HCA | HCA Healthcare |
| Manufacturing | CAT | Caterpillar Inc. |
| Manufacturing | DE | Deere & Company |
| Manufacturing | GE | General Electric Co. |
| Services | ADP | Automatic Data Processing |
| Services | PAYX | Paychex Inc. |
| Retail | WMT | Walmart Inc. |
| Retail | TGT | Target Corporation |
| Retail | DG | Dollar General Corp. |

---

## Testing

```bash
# Full suite
pytest tests/ -v

# CS5 only
pytest tests/cs5/ -v

# CS4 RAG pipeline (relied on by CS5 agents)
pytest tests/cs4/ -v

# With coverage
pytest tests/ --cov=app --cov-report=term-missing
```

### CS5 Test Coverage

| File | What It Covers |
|---|---|
| `tests/cs5/test_history_tracker.py` | Assessment history store and retrieval |
| `tests/cs5/test_portfolio_data_service.py` | PortfolioDataService integration with CS1–CS4 |

### CS4 Test Coverage (relied on by CS5 agents)

| File | Tests | What It Covers |
|---|:---:|---|
| `test_justify_api.py` | 5 | API status codes, response schema, error handling |
| `test_hyde_wiring.py` | 5 | HyDE LLM call, retrieval improvement, field population |
| `test_gap_analysis.py` | 8 | Gap detection, `_assess_strength()` thresholds |
| `test_hybrid.py` | 6 | RRF + BM25 fusion, dense/sparse retrieval correctness |
| `test_evidence_indexing_dag.py` | 6 | DAG task logic, XCom, dimension mapping |

---

## Deployment

Deployed on AWS EC2.

| Service | URL | Description |
|---|---|---|
| FastAPI + MCP bridge | http://3.238.229.221:8000 | REST API |
| Streamlit UI | http://3.238.229.221:8501 | Portfolio dashboard |
| Airflow | http://3.238.229.221:8080 | DAG orchestration |

```bash
# Docker
cd docker && docker compose up -d

# Airflow
cd airflow && docker compose -f docker-compose-airflow.yml up -d
```

---

## Known Limitations

| Limitation | Detail |
|---|---|
| MCP server deployment | `mcp/server.py` is commented out in production pending full integration; `server_test.py` is the active exercisable version |
| HITL in exercise mode | `hitl_approval_node` auto-approves — production requires a webhook to pause/resume the LangGraph checkpoint |
| Mem0 persistence | Uses in-memory backend in exercise mode; install `mem0ai` for durable cross-session storage |
| Authentication | Not implemented — production requires JWT + RBAC |
| ChromaDB volume isolation | Airflow and FastAPI use separate ChromaDB instances unless a shared Docker volume is mounted |
| Leadership 403s | Some company websites (e.g. Microsoft) block scraping — falls back to hardcoded data for known companies |
| HyDE latency | Each `/justify` call incurs an extra LLM round-trip (~1–2 s) for hypothesis generation |

---

## AI Tools Disclosure

| Tool | Usage |
|---|---|
| Claude (Anthropic) | Code debugging, architecture design, documentation, IC memo generation, RAG justification, LLM-based leadership extraction |
| GitHub Copilot | Code autocompletion during development |

All code was reviewed, understood, and tested by team members before inclusion.

---

## Team Contributions

### CS5 Task Ownership

| Task | Prachi Pradhan | Samiksha Gupta | Siddharth Shukla |
|---|---|---|---|
| MCP Server Core | ✓ | | |
| MCP Resources & Prompts | ✓ | | |
| Specialist Agents | ✓ | | |
| Prometheus Metrics | ✓ | | |
| Bonus: IC Memo (Word) | ✓ | | |
| Portfolio Data Service | | ✓ | |
| Assessment History Tracking | | ✓ | |
| Portfolio Dashboard | | ✓ | |
| Fund-AI-R Calculator | | ✓ | |
| Bonus: Investment Tracker | | ✓ | |
| Evidence Display | | | ✓ |
| LangGraph State Definitions | | | ✓ |
| Supervisor + HITL | | | ✓ |
| Due Diligence Workflow | | | ✓ |
| Bonus: LP Letter Generator | | | ✓ |

**Shared:** CS client interfaces · `pyproject.toml` · `docker-compose` · README · `test_mcp_integration.py`

### Contact

| Name | Email |
|---|---|
| Prachi Pradhan | pradhanprac@northeastern.edu |
| Samiksha Gupta | gupta.samik@northeastern.edu |
| Siddharth Shukla | shukla.sid@northeastern.edu |

---

## Resources

| Resource | Link |
|---|---|
| CS5 Assignment (v4) | `PE_OrgAIR_CaseStudy5_Agentic_v4.pdf` |
| FastMCP Documentation | https://github.com/jlowin/fastmcp |
| LangGraph Documentation | https://langchain-ai.github.io/langgraph/ |
| Model Context Protocol | https://modelcontextprotocol.io |
| LangGraph MemorySaver | https://langchain-ai.github.io/langgraph/reference/checkpoints/ |
| Prometheus Python Client | https://github.com/prometheus/client_python |
| Anthropic API | https://docs.anthropic.com |
| QuantUniversity | https://www.quantuniversity.com |

---

*PE Org-AI-R Platform — Case Study 5: Agentic Portfolio Intelligence*
*Big Data and Intelligent Analytics, Northeastern University, Spring 2026*