# System Architecture — InsightFlow AI v1

**Phase:** 6 · **Status:** Draft for product-owner approval · **Date:** 2026-11-25
**Related:** `architecture/data-model.md`, `architecture/AI-architecture.md`, `architecture/security.md`, `implementation/roadmap.md`

---

## 1. Architecture in one paragraph (product language)
The web app (Next.js) is what users see. It talks to one backend service (Python FastAPI) that does the real work:
- reading spreadsheets
- storing approved definitions
- asking the AI model to *plan* an answer
- checking that plan against strict rules
- calculating the numbers with a database engine (DuckDB) that the AI cannot control

Every number travels with a receipt, and every action is logged. The AI never calculates and never writes the SQL that runs. Uploaded files are converted to an efficient columnar format (Parquet) and stored per workspace. Metadata (users, mappings, metrics, packs, audit records) lives in PostgreSQL.

## 2. Component diagram

```mermaid
flowchart LR
  subgraph Client
    UI[Next.js app<br/>Preparer UI + Review view]
  end
  subgraph Backend[FastAPI service - Python]
    API[REST API + auth middleware]
    ING[Ingestion & profiling<br/>pandas/openpyxl → Parquet]
    MAP[Mapping service]
    CAT[Metric catalogue<br/>semantic layer]
    ORCH[AI orchestrator]
    VAL[Plan validator]
    COMP[SQL compiler<br/>templates only]
    EXE[Query executor<br/>DuckDB, read-only]
    RCPT[Receipt builder]
    BP[Blueprint service<br/>schema + validation]
    GUARD[Number guard]
    PDF[PDF renderer<br/>Playwright]
    AUD[Audit & usage logger]
  end
  subgraph Managed
    PG[(PostgreSQL<br/>metadata + audit)]
    ST[(Object storage<br/>raw files + Parquet)]
    AUTH[Auth provider]
    LLM[[Claude API]]
  end

  UI -->|HTTPS + JWT| API
  API --> ING --> ST
  ING --> PG
  API --> MAP --> ORCH
  API --> ORCH
  ORCH <-->|schema + samples / plans / commentary| LLM
  ORCH --> VAL --> CAT
  VAL --> COMP --> EXE --> ST
  EXE --> RCPT --> PG
  ORCH --> GUARD
  API --> BP --> VAL
  BP --> PDF
  API --> AUD --> PG
  UI --> AUTH
  API --> AUTH
```

## 3. Request flow: answering a question

```mermaid
sequenceDiagram
  participant U as User
  participant A as API
  participant O as AI orchestrator
  participant L as Claude API
  participant V as Validator
  participant C as SQL compiler
  participant D as DuckDB
  participant R as Receipt builder
  U->>A: "Why is gross margin below budget this quarter?"
  A->>O: question + workspace context
  O->>L: catalogue (IDs, dims, options) + question → QueryPlan JSON (structured output)
  L-->>O: QueryPlan {metric: GM_PCT, compare: budget, period: fiscal_quarter current, breakdown: region}
  O->>V: validate plan
  alt invalid / ambiguous / unsupported
    V-->>A: clarification or refusal (no numbers)
  else valid
    V->>C: validated plan
    C->>D: parameterised SQL over workspace Parquet (read-only, time + row limits)
    D-->>R: result table
    R-->>O: result + receipt
    O->>L: result table + receipt → explanation text
    L-->>O: explanation
    O->>O: number guard (all numbers ∈ result)
    O-->>A: answer + chart spec + receipt
  end
  A-->>U: verified answer
```

## 4. Technology decisions

| Area | Recommendation | Alternatives considered | Trade-off / why |
|---|---|---|---|
| **Frontend** | Next.js (App Router) + React + TypeScript + Tailwind + shadcn/ui | Vite SPA; Remix | Next.js has mature routing and server components for the review view, and is widely documented. shadcn/ui gives accessible primitives we own (not a black-box library) |
| **Charts** | **Recharts** | Plotly, ECharts, Vega-Lite | React-native, light, and easy to theme with tokens. Plotly is heavier and harder to make look enterprise-calm. The chart spec is our own JSON, so the library is swappable |
| **Backend** | **Python 3.12 + FastAPI + Pydantic v2** | Node/TypeScript backend | Python has the best data tooling (pandas, DuckDB, openpyxl). Pydantic schemas double as LLM structured-output schemas. Cost: two languages in the stack |
| **Analytics engine** | **DuckDB** (in-process) over Parquet | pandas-only; Postgres for analytics | DuckDB is fast, deterministic, SQL-based (auditable), runs read-only, and needs no separate cluster. pandas is used only for ingestion |
| **Metadata DB** | **PostgreSQL** (via Supabase) | SQLite, MySQL | Standard. Row-level security for tenant isolation |
| **Auth** | **Supabase Auth** | Clerk, Auth0, NextAuth | One vendor for DB + auth + storage reduces MVP setup. JWTs verified by FastAPI. Clerk has a nicer UI but is a second vendor |
| **File storage** | **Supabase Storage** (S3-compatible), private buckets per workspace path | AWS S3, Cloudflare R2 | Same vendor. S3-compatible, so migration stays possible |
| **LLM** | **Anthropic Claude API** via the official Python SDK; see `AI-architecture.md` | OpenAI API | One provider with structured outputs keeps the MVP simple. A thin provider interface keeps a switch possible (decision DEC-013) |
| **PDF** | **Playwright (headless Chromium)** renders the same pack page | WeasyPrint, ReportLab | One renderer for web and PDF means what the user sees is what gets exported |
| **Background jobs** | FastAPI background tasks at first; **arq + Redis** when uploads or PDFs exceed request time | Celery | Start simple; add a queue when measurements show the need |
| **Testing** | pytest (backend, accuracy benchmark), Vitest + Testing Library (frontend), Playwright (E2E) | — | The benchmark suite runs in CI |

## 5. Deployment architecture (early-stage MVP)

```mermaid
flowchart LR
  User((Browser)) --> V[Vercel<br/>Next.js frontend]
  V -->|HTTPS| F[Fly.io or Render<br/>FastAPI container<br/>+ Playwright]
  F --> S[(Supabase<br/>Postgres · Auth · Storage)]
  F --> L[[Claude API]]
  F -.later.-> Q[(Redis queue + worker)]
```

| Choice | Why | Cost/effort note |
|---|---|---|
| Vercel for the frontend | Zero-ops Next.js hosting, preview deployments | Free/low tier fits the MVP |
| Fly.io or Render for the API | Simple container hosting with enough memory for DuckDB and Chromium | One small instance to start; DuckDB is memory-bound, so size for files ≤ 50 MB |
| Supabase | Managed Postgres + Auth + Storage | Choose an EU or US region according to target customers (data residency) |
| Environments | `local` (Docker Compose), `preview`, `production` | Secrets via each platform's secret manager; `.env.example` in the repo |

**Local development:** Docker Compose runs Postgres, MinIO (S3-compatible), the API and the web app. The Supabase CLI is an alternative.

## 6. Module boundaries (backend packages)
```
api/            routers, auth deps, request/response schemas
ingestion/      file validation, sheet parsing, profiling, Parquet writing
mapping/        canonical field registry, LLM mapping proposals, approval
semantic/       metric catalogue, definitions, dimension applicability, versions
planning/       LLM orchestrator, QueryPlan schema, clarification/refusal
validation/     plan validator (pure functions, heavily tested)
compiler/       plan → SQL templates (pure functions, heavily tested)
execution/      DuckDB session factory (read-only, limits), result typing
receipts/       receipt builder
packs/          blueprint schema, templates, validation, rendering data
narrative/      explanation + commentary generation, number guard
exports/        PDF rendering, export history
audit/          append-only audit + usage events
evaluation/     benchmark runner, ground-truth computation
```
**Extensibility (other functions later):** a new business function is a new *metric pack* (canonical fields + metric definitions + pack templates) registered in `semantic/` and `packs/`. Planner, validator, compiler and receipts don't change. This is how the "add functions without rebuilding" requirement is met.

## 7. Key architectural principles → where they are enforced
| Principle | Enforced in |
|---|---|
| LLM never invents numbers | `planning` returns plans only; `narrative` number guard |
| LLM proposes, backend validates and executes | `validation` + `compiler` + `execution` |
| Approved metric definitions | `semantic` catalogue versions; the validator rejects unapproved metrics |
| Separate retrieval from language | Execution happens before narrative; narrative gets only results + receipts |
| User data isolation | Postgres RLS, storage paths, per-request DuckDB sessions scoped to the workspace's files |
| Permissions | Role checks in API dependencies; Reviewer endpoints are a subset |
| Auditability | `audit` writes on every plan, execution, approval, share |
| Validate generated dashboards | `packs` blueprint schema + catalogue validation |
| No unrestricted LLM SQL | Only `compiler` templates produce SQL; LLM output is never executed |
| Modular, extensible | Package boundaries above; metric packs |

## 8. Observability
- Structured JSON logs with request ID, workspace ID (hashed) and timings. **No financial values in logs.**
- Metrics: latency per stage (plan, validate, execute, narrate), LLM tokens and cost, refusal and clarification rates, error rates.
- Error tracking (e.g. Sentry) with PII scrubbing.
