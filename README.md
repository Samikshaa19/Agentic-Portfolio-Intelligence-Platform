# PE Org-AI-R Platform

> **Private Equity AI Readiness Assessment Platform**
> Quantifying the Say-Do Gap Between AI Claims and AI Investment

**Authors:** Prachi Pradhan · Samiksha Gupta · Siddharth Shukla
**Course:** Big Data and Intelligent Analytics — Northeastern University, Spring 2026
**Instructor:** Sri Krishnamurthy

[![FastAPI](https://img.shields.io/badge/FastAPI-0.110-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![Snowflake](https://img.shields.io/badge/Snowflake-Database-29B5E8?logo=snowflake)](https://snowflake.com)
[![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit)](https://streamlit.io)
[![ChromaDB](https://img.shields.io/badge/ChromaDB-RAG-orange)](https://docs.trychroma.com)
[![Airflow](https://img.shields.io/badge/Airflow-2.x-017CEE?logo=apacheairflow)](https://airflow.apache.org)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python)](https://python.org)

---

## Table of Contents

- [Overview](#overview)
- [The Org-AI-R Formula](#the-org-ai-r-formula)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Case Studies](#case-studies)
- [Target Companies](#target-companies)
- [Prerequisites](#prerequisites)
- [Installation & Setup](#installation--setup)
- [Configuration](#configuration)
- [Running the Platform](#running-the-platform)
- [API Documentation](#api-documentation)
- [Scoring Pipeline](#scoring-pipeline)
- [RAG & Search Pipeline (CS4)](#rag--search-pipeline-cs4)
- [Evidence Collection](#evidence-collection)
- [Testing](#testing)
- [Deployment](#deployment)
- [Known Limitations](#known-limitations)
- [AI Tools Disclosure](#ai-tools-disclosure)
- [Team Contributions](#team-contributions)
- [Resources](#resources)

---

## Overview

The PE Org-AI-R platform helps private equity firms assess the **AI readiness** of portfolio companies and acquisition targets. It exposes the **Say-Do Gap** — the difference between what companies claim about AI in SEC filings versus their actual AI investment signals.

**CS4 extends the platform with a full RAG & Search pipeline** that answers the IC's core question: *"Why did JPMorgan score 72 on AI Governance?"* — with cited evidence, identified gaps, and an LLM-generated IC memo paragraph.

### Core Capabilities

| Capability | Description |
|---|---|
| Say-Do Gap Analysis | Compares AI rhetoric in SEC filings vs. actual investment signals |
| Multi-Dimensional Scoring | Evaluates 7 weighted AI-readiness dimensions |
| Full Org-AI-R Pipeline | End-to-end: evidence → V^R → H^R → Synergy → Final Score |
| Evidence Collection | Automated ingestion from SEC EDGAR, job boards, patents, websites |
| **RAG Evidence Search** | **Hybrid ChromaDB + BM25 + RRF search over indexed evidence** |
| **Score Justification** | **LLM-generated IC memos with cited evidence and gap analysis** |
| **IC Meeting Prep** | **One-click package: strengths, risks, and justifications across all 7 dimensions** |
| **HyDE Query Expansion** | **Hypothetical Document Embeddings improve retrieval recall** |
| **Nightly Indexing DAG** | **Airflow pipeline keeps ChromaDB fresh from CS2 signals** |
| Investment Memo Generation | PE-style memos via Claude AI (Anthropic) |

### Deployed Links

| Resource | URL |
|---|---|
| Live Application | http://3.238.229.221:8501/ |
| Swagger API | https://pe-orgair-api.onrender.com/docs |
| Codelab | https://codelabs-preview.appspot.com/?file_id=1kX1iQqu4YM3XUEZyI9U2A-_b2k6D39ZAeFSnF4FmIyA#0 |
| Video Presentation | [Watch on SharePoint](https://northeastern-my.sharepoint.com/:v:/g/personal/gupta_samik_northeastern_edu/IQBrKEc8Zd2USaNVIIV2BxKPAVKVQtjK0oMoku1AV12N2iA) |

---

## The Org-AI-R Formula

```
Org-AI-Rⱼ,ₜ = (1 − β) · [α · V^R_org,j(t) + (1 − α) · H^R_org,k(t)] + β · Synergy(V^R, H^R)
```

| Symbol | Value | Description |
|:---:|:---:|---|
| α | 0.60 | Idiosyncratic weight (company-specific factors) |
| β | 0.12 | Synergy weight (alignment effects) |
| λ | 0.25 | Non-compensatory CV penalty coefficient |
| δ | 0.15 | Position adjustment coefficient |

### V^R Formula (Venture Readiness)

```
V^R = D̄_w × (1 − 0.25 × CV_D) × TalentRiskAdj
TalentRiskAdj = 1 − 0.15 × max(0, TC − 0.25)
```

### H^R Formula (Industry Readiness)

```
H^R = H^R_base × (1 + 0.15 × PositionFactor)
```

---

## Architecture

```
CS1 (Company Service)  CS2 (Evidence Collection)  CS3 (Scoring Engine)
        │                        │                         │
        └────────────────────────┼─────────────────────────┘
                                 │
                         CS4 RAG Service
                                 │
              ┌──────────────────┼──────────────────┐
              │                  │                  │
     HybridRetriever      JustificationPipeline   AirflowDAG
     (ChromaDB+BM25+RRF)  (Match→Gaps→LLM)       (Nightly Index)
              │                  │
      HyDERetriever         ICOrchestrator
      (Query Expansion)     (7-dim Package)
              │
       FastAPI Endpoints          Streamlit UI
       /search                    Investment Search
       /search/dimensions         Score Justification
       /justify                   IC Meeting Prep
       /rag/ic-prep               Assessment Dashboard
```

---

## Project Structure

```text
pe-org-air-platform/
│
├── app/
│   ├── main.py
│   ├── models/
│   ├── routers/
│   │   ├── search.py              ← CS4: hybrid evidence search
│   │   ├── justify.py             ← CS4: RAG score justification
│   │   └── ic_prep.py             ← CS4: IC meeting package
│   ├── services/
│   │   ├── retrieval/
│   │   │   ├── hybrid.py          ← HybridRetriever + HyDERetriever
│   │   │   └── dimension_mapper.py
│   │   ├── generation/
│   │   │   └── generator.py       ← CitedEvidence + _match_to_rubric()
│   │   ├── justification/
│   │   │   ├── generate_justification.py
│   │   │   ├── gap_analysis.py    ← _identify_gaps() + _assess_strength()
│   │   │   └── llm_orchestration.py
│   │   ├── workflows/
│   │   │   ├── ic_orchestrator.py
│   │   │   └── ic_strengths_risks.py
│   │   ├── integration/
│   │   │   ├── cs1_company_service.py
│   │   │   ├── cs2_client.py
│   │   │   └── cs3_client.py
│   │   └── llm/
│   │       └── router.py          ← LiteLLM multi-provider router
│   ├── scoring/
│   └── pipelines/
│
├── streamlit_ui/
│   ├── home.py
│   ├── pages/
│   │   ├── assessment.py          ← CS4: Org-AI-R score breakdown
│   │   ├── justification.py       ← CS4: RAG score justification
│   │   ├── ic_prep.py             ← CS4: IC meeting package
│   │   ├── investment_search.py   ← CS4: hybrid evidence search (3 tabs)
│   │   ├── collection_dashboard.py
│   │   ├── data_management.py
│   │   ├── hr_calculator.py
│   │   ├── scoring_memo.py
│   │   ├── signal_analysis.py
│   │   └── vr_calculator.py
│   └── utils/
│       ├── api_client.py
│       └── shared.py              ← CS4: shared constants + helpers
│
├── airflow/
│   ├── dags/
│   │   └── evidence_indexing_dag.py  ← CS4: nightly ChromaDB indexing
│   ├── Dockerfile
│   └── docker-compose-airflow.yml
│
├── scripts/
│   └── populate_chromadb.py       ← CS4: local ChromaDB population
│
├── tests/
│   └── cs4/
│       ├── test_justify_api.py
│       ├── test_hyde_wiring.py
│       ├── test_gap_analysis.py
│       ├── test_hybrid.py
│       └── test_evidence_indexing_dag.py
│
├── chroma_data/                   ← local ChromaDB (gitignored)
├── docker/
│   └── docker-compose.yml
├── .env.example
├── pyproject.toml
└── README.md
```

---

## Case Studies

### Case Study 1 — Platform Foundation
Company service, Snowflake schema, Redis caching, assessment state machine, FastAPI endpoints.

### Case Study 2 — Evidence Collection
SEC EDGAR pipeline, job signal collector, patent signals, tech stack detection, leadership scoring, Say Score analyzer.

### Case Study 3 — AI Scoring Engine
Evidence mapper, rubric scorer, V^R / H^R / Synergy / Org-AI-R calculators, Glassdoor collector, board analyzer, confidence intervals.

### Case Study 4 — RAG & Search

| Lab | Task | Description |
|---|---|---|
| Lab 7 | 7.0a | CS1 Company Service Client — TTL-cached company context |
| Lab 7 | 7.0b | CS2 Evidence Client — rich content paragraph builder |
| Lab 7 | 7.0c | CS3 Scoring Client — dimension scores + rubric data |
| Lab 8 | 8.0a | Dimension Mapper — CS2 signals → 7 dimensions with weights |
| Lab 8 | 8.0b | HybridRetriever — ChromaDB dense + BM25 sparse + RRF fusion |
| Lab 8 | 8.0c | Evidence Indexing DAG — nightly Airflow pipeline to ChromaDB |
| Lab 8 | 8.0d | Analyst Notes Collector — submit interviews and DD findings |
| Lab 8 | 8.0e | HyDERetriever — hypothetical document embedding query expansion |
| Lab 9 | 9.0a | Evidence Matcher — `_match_to_rubric()` with keyword scoring |
| Lab 9 | 9.0b | Gap Analysis — `_identify_gaps()` and `_assess_strength()` |
| Lab 9 | 9.0c | LLM Orchestration — IC memo generation with PII/injection protection |
| Lab 9 | 9.0d | Justification Coordinator — `generate_justification()` wiring |
| Lab 10 | 10.0a | IC Orchestrator — `prepare_meeting()` across all 7 dimensions |
| Lab 10 | 10.0b | Strengths & Risks — Level ≥ 4 strengths, talent/evidence risks |
| Lab 11 | 11.0a | Search API — `GET /search` and `GET /search/dimensions` |
| Lab 11 | 11.0b | Justification API — `POST /justify` with HyDE retriever |
| Lab 11 | 11.0c | IC Prep API — `POST /rag/ic-prep` with focus_dimensions |
| Lab 11 | 11.0d | Test Suite — justify API, HyDE wiring, gap analysis |

---

## Target Companies

| Sector | Ticker | Company |
|---|:---:|---|
| Manufacturing | CAT | Caterpillar Inc. |
| Manufacturing | DE | Deere & Company |
| Manufacturing | GE | General Electric Co. |
| Healthcare | UNH | UnitedHealth Group |
| Healthcare | HCA | HCA Healthcare |
| Services | ADP | Automatic Data Processing |
| Services | PAYX | Paychex Inc. |
| Retail | WMT | Walmart Inc. |
| Retail | TGT | Target Corporation |
| Retail | DG | Dollar General Corp. |
| Financial | JPM | JPMorgan Chase |
| Financial | GS | Goldman Sachs |
| Technology | NVDA | NVIDIA Corporation |

---

## Prerequisites

- Python 3.11–3.13
- Docker & Docker Compose 2.0+
- Snowflake account (warehouse, database, schema)
- AWS account (S3 bucket + IAM credentials)
- Anthropic API key (for justification + memo generation)
- LiteLLM-compatible API key (OpenAI or Anthropic) for HyDE

---

## Installation & Setup

### 1. Clone the Repository

```bash
git clone <repository-url>
cd pe-org-air-platform
```

### 2. Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env`:

```env
# Snowflake
SNOWFLAKE_ACCOUNT=your_account_identifier
SNOWFLAKE_USER=your_username
SNOWFLAKE_PASSWORD=your_password
SNOWFLAKE_DATABASE=PE_ORGAIR
SNOWFLAKE_SCHEMA=PUBLIC
SNOWFLAKE_WAREHOUSE=COMPUTE_WH

# Redis
REDIS_HOST=redis
REDIS_PORT=6379

# AWS S3
AWS_ACCESS_KEY_ID=your_access_key_id
AWS_SECRET_ACCESS_KEY=your_secret_access_key
AWS_REGION=us-east-1
S3_BUCKET=your_s3_bucket_name

# LLM (for justification + HyDE)
ANTHROPIC_API_KEY=your_anthropic_api_key
OPENAI_API_KEY=your_openai_api_key       # optional fallback
CLAUDE_MODEL=claude-haiku-4-5-20251001

# Airflow (for evidence indexing DAG)
AIRFLOW_API_BASE=http://localhost:8080/api/v1
CS2_API_BASE=http://host.docker.internal:8000/api/v1
CS4_CHROMA_DIR=/opt/airflow/chroma_db
```

### 3. Install Dependencies

```bash
poetry install
playwright install chromium
```

### 4. Populate ChromaDB (CS4)

Before using search or justification, index evidence into ChromaDB:

```bash
# Start FastAPI first
poetry run uvicorn app.main:app --reload --port 8000

# Then populate ChromaDB from CS2 signals
poetry run python scripts/populate_chromadb.py
```

### 5. Run with Docker

```bash
cd docker
docker compose up -d
```

### 6. Run Airflow (Evidence Indexing)

```bash
cd airflow
docker compose -f docker-compose-airflow.yml up -d
```

Airflow UI: `http://localhost:8080` (airflow / airflow)
Enable the `evidence_indexing_nightly` DAG to run at 2 AM automatically, or trigger manually.

### 7. Start the Streamlit UI

```bash
poetry run streamlit run streamlit_ui/home.py
```

UI: `http://localhost:8501`

---

## Configuration

### Environment Variables Reference

| Variable | Required | Description |
|---|:---:|---|
| SNOWFLAKE_* | Yes | Snowflake connection credentials |
| REDIS_HOST / REDIS_PORT | Yes | Redis cache |
| AWS_* / S3_BUCKET | Yes | S3 for memos and Glassdoor data |
| ANTHROPIC_API_KEY | Yes | LLM for justification + HyDE |
| OPENAI_API_KEY | No | LiteLLM fallback provider |
| AIRFLOW_API_BASE | No | Airflow REST API for DAG triggers |
| CS2_API_BASE | No | CS2 signals endpoint (used by DAG) |
| CS4_CHROMA_DIR | No | ChromaDB path inside Airflow container |

---

## Running the Platform

### Two terminals required

```bash
# Terminal 1 — FastAPI backend
poetry run uvicorn app.main:app --reload --port 8000

# Terminal 2 — Streamlit UI
poetry run streamlit run streamlit_ui/home.py
```

### Collect Evidence

```bash
python scripts/collect_evidence.py --companies all --signals all
python scripts/collect_evidence.py --companies JPM,GS --signals job,leadership
```

### Populate ChromaDB (CS4)

```bash
poetry run python scripts/populate_chromadb.py
```

---

## API Documentation

Interactive docs: `http://localhost:8000/docs`

### CS4 RAG Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/v1/search` | Hybrid evidence search (dense + BM25 + RRF) |
| `GET` | `/api/v1/search/dimensions` | Search all 7 dimensions simultaneously |
| `POST` | `/api/v1/justify` | RAG score justification with cited evidence |
| `POST` | `/api/v1/rag/ic-prep` | Full IC meeting package across dimensions |

### `POST /api/v1/justify` — Request Body

```json
{
  "company_id": "JPM",
  "dimension": "ai_governance",
  "score": 72.1,
  "level": 3,
  "level_name": "Developing",
  "rubric_criteria": "Basic AI governance policies in place",
  "rubric_keywords": ["governance", "ethics", "policy", "oversight"],
  "top_k": 15
}
```

### `POST /api/v1/rag/ic-prep` — Request Body

```json
{
  "company_id": "NVDA",
  "focus_dimensions": ["ai_governance", "talent"]  // optional
}
```

### `POST /api/v1/rag/ic-prep` — Response Structure

```json
{
  "company_id": "NVDA",
  "overall_score": 63.6,
  "recommendation": "PROCEED WITH CAUTION",
  "executive_summary": "...",
  "strengths": ["Ai Governance: Level 5 (Excellent) — 5 evidence items"],
  "risks": ["High talent concentration (0.28) — key person risk"],
  "dimensions": [
    {
      "key": "ai_governance",
      "label": "AI Governance",
      "score": 84.7,
      "level": 5,
      "level_name": "Excellent",
      "summary": "...",
      "gap": "No evidence of 'ISO 42001 certification'"
    }
  ]
}
```

---

## Scoring Pipeline

### 7 AI-Readiness Dimensions

| Dimension | Default Weight | Description |
|---|:---:|---|
| Data Infrastructure | 0.25 | Data storage, pipelines, quality |
| AI Governance | 0.20 | Policies, ethics, risk controls |
| Technology Stack | 0.15 | ML tooling, MLOps, cloud platforms |
| Talent & Skills | 0.15 | AI/ML hiring depth and skill diversity |
| Leadership & Vision | 0.10 | Executive commitment, AI strategy |
| Use Case Portfolio | 0.10 | Deployed AI use cases and ROI |
| Culture & Change | 0.05 | Innovation culture and agility |

### Path A + Path B Score Combination

```
Combined Score = 0.60 × Path A (quantitative) + 0.40 × Path B (qualitative)
```

---

## RAG & Search Pipeline (CS4)

### Architecture

```
Query
  │
  ├──► dense_retrieve()   ChromaDB cosine similarity  (weight 0.6)
  │    SentenceTransformer('all-MiniLM-L6-v2')
  │
  └──► sparse_retrieve()  BM25Okapi keyword ranking   (weight 0.4)
              │
              ▼
        _rrf_fusion()
        RRF_score(d) = Σ_r  w_r / (rrf_k + rank_r(d))
              │
              ▼
        Top-k RetrievedDocument list
```

### HyDE Query Expansion

Used automatically on `/justify` calls. Short rubric keywords (e.g. `"board AI oversight"`) are expanded into a hypothetical evidence passage by the LLM before embedding:

```
Original query: "board AI oversight"
        │
        ▼
LLM generates hypothesis:
"The Board established a dedicated AI Risk Committee in 2022,
 with quarterly oversight of model governance, chaired by an
 independent director with machine learning expertise."
        │
        ▼
blended_query = original_query + " " + hypothesis
        │
        ▼
HybridRetriever.retrieve(blended_query, ...)
```

### Justification Pipeline

```
(score, dimension)
        │
        ▼ Step 1 — HyDE retrieval
retrieved_docs (top 15)
        │
        ▼ Step 2 — _match_to_rubric()   [Member B]
cited_evidence (top 5, keyword-ranked)
        │
        ▼ Step 3 — _identify_gaps()     [Member A]
gaps (up to 5, next-level keywords missing from evidence)
        │
        ▼ Step 4 — _assess_strength()   [Member A]
evidence_strength: strong | moderate | weak
        │
        ▼ Step 5 — orchestrate_justification()  [Member C]
summary (150–200 word IC memo paragraph)
```

### Nightly Evidence Indexing DAG

```
Every night at 2 AM:
  fetch_evidence  → GET /api/v1/companies → GET /api/v1/signals/companies/{id}
  index_evidence  → DimensionMapper + HybridRetriever.index_documents()
```

The DAG is idempotent — re-runs silently skip already-indexed signals via ChromaDB's upsert behaviour.

---

## Evidence Collection

### What Companies SAY (SEC Filings)

| Filing | Sections | Purpose |
|---|---|---|
| 10-K | Item 1, Item 1A, Item 7 | Strategy, risks, investment |
| DEF 14A | Board Bios, Exec Compensation | Governance, leadership |

### What Companies DO (External Signals)

| Signal | Source | Weight |
|---|---|:---:|
| Technology Hiring | LinkedIn + Indeed | 30% |
| Innovation Activity | Google Patents | 25% |
| Digital Presence | Tech blogs + GitHub | 25% |
| Leadership Signals | Company websites | 20% |

---

## Testing

### Run All Tests

```bash
# All tests
pytest tests/ -v

# CS4 RAG pipeline tests only
pytest tests/cs4/ -v

# Specific test modules
pytest tests/cs4/test_justify_api.py -v
pytest tests/cs4/test_hyde_wiring.py -v
pytest tests/cs4/test_gap_analysis.py -v

# With coverage
pytest tests/cs4/ --cov=app --cov-report=term-missing
```

### CS4 Test Coverage

| File | Tests | What It Covers |
|---|---|---|
| `test_justify_api.py` | 5 | API status codes, response schema, error handling |
| `test_hyde_wiring.py` | 5 | HyDE LLM call fires, retrieval improves, fields populated |
| `test_gap_analysis.py` | 8 | Gap detection accuracy, `_assess_strength()` thresholds |
| `test_hybrid.py` | RRF + BM25 | Fusion scores, dense/sparse retrieval |
| `test_evidence_indexing_dag.py` | 6 | DAG task logic, XCom, dimension mapping |

---

## Deployment

Deployed on [AWS EC2](http://3.238.229.221:8000)

| Service | Type | Description | URL |
|---|---|---|
| pe-orgair-api | Web (Python) | FastAPI backend | http://3.238.229.221:8000 |
| pe-orgair-ui | Web (Python) | Streamlit frontend | http://3.238.229.221:8501 |
| pe-orgair-redis | Redis | Cache layer | - |
| pe-orgair-airflow | Airflow | DAG orchestration | http://3.238.229.221:8080 |

---

## Known Limitations

| Limitation | Description |
|---|---|
| Authentication | Not implemented — production requires JWT + RBAC |
| BM25 `$and` filter | Sparse retriever does not support ChromaDB's `$and` syntax — only dense results contribute to RRF for dimension-filtered queries |
| Streaming budget | `/justify/stream` bypasses `ModelRouter.complete()` — no token budget is checked |
| ChromaDB volume | Airflow and FastAPI use separate ChromaDB instances unless a shared Docker volume is configured |
| HyDE latency | Each `/justify` call makes an additional LLM round-trip for hypothesis generation (~1–2 s extra) |
| min_confidence lock-in | CS2 evidence filtered below 0.5 confidence at index time cannot be retrieved without a full re-index |

---

## AI Tools Disclosure

| Tool | Usage |
|---|---|
| Claude (Anthropic) | Code debugging, architecture design, documentation, investment memo generation, RAG justification summaries |
| GitHub Copilot | Code autocompletion during development |

All code was reviewed, understood, and tested by team members before inclusion.

---

## Team Contributions

### CS4 Task Ownership

| Topic | Siddharth Shukla | Samiksha Gupta | Prachi Pradhan |
|---|---|---|---|
| API Client (httpx) | CS1 client | CS3 client | CS2 client |
| Dimension Mapping | Weights dict | Primary dimension | Source mapping |
| LiteLLM Router | Budget tracker | Core router | Fallback logic |
| Vector Search | BM25 sparse | RRF + HyDE | Dense embeddings |
| Justification | Gap analysis | Evidence match (`_match_to_rubric`) | LLM orchestration |
| IC Workflow | Strengths & risks | Streamlit UI | IC orchestrator + Analyst notes collector |
| APIs & DevOps | Justify API | Airflow + Docker | Search API |

### Contact

| Name | Email |
|---|---|
| Prachi Pradhan | pradhanprac@northeastern.edu |
| Samiksha Gupta | gupta.samik@northeastern.edu |
| Siddharth Shukla | shukla.sid@northeastern.edu |

---

---

## Resources

| Resource | Link |
|---|---|
| ChromaDB | https://docs.trychroma.com |
| LiteLLM Router | https://docs.litellm.ai/docs/routing |
| RRF Paper (Cormack et al., 2009) | https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf |
| HyDE Paper (Gao et al., 2023) | https://arxiv.org/abs/2212.10496 |
| rank-bm25 | https://github.com/dorianbrown/rank_bm25 |
| SentenceTransformers all-MiniLM-L6-v2 | https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2 |
| Apache Airflow | https://airflow.apache.org/docs |
| FastAPI | https://fastapi.tiangolo.com |
| Pydantic v2 | https://docs.pydantic.dev |
| Anthropic API | https://docs.anthropic.com |
