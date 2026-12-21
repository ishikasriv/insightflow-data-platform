# InsightFlow Data Platform

A finance data platform that takes the monthly spreadsheets a finance team already collects and turns them into **numbers you can verify**:

- **Medallion architecture on Postgres.**
  - **Bronze:** raw files exactly as received, with full lineage.
  - **Silver:** typed, cleaned and de-duplicated data; bad rows are quarantined with a reason.
  - **Gold:** a star schema plus governed metric definitions.
- **Data profiling and data quality checks** between every layer, stored and scored (dbt tests).
- **Cross-report reconciliation:** the same figure from two source reports must agree, or it's flagged.
- **The SQL behind every number.** Each metric shows the exact query against the gold layer, with a "run it yourself" button that re-executes it read-only and shows the same result.
- **Measured confidence:** metric accuracy against an independently written calculator, DQ pass rate and reconciliation status. Three measured numbers, not a marketing figure.

This is the data-engineering rebuild of the InsightFlow AI product prototype (a separate project). That prototype is kept unchanged; its decisions and docs are copied for reference into `docs/context/`.

## See it
**Live demo: https://insightflow-data-platform.streamlit.app.** Choose **Look around as a guest** for read-only access with no account, or sign in with Google. The data is synthetic. The app runs on free tiers: if nobody has used it for a while, the first visit may ask you to wake it, which takes about a minute.

![Sign-in: Google, or look around as a guest](docs/images/sign-in.png)

![Home: three measured confidence numbers and the row counts in each layer](docs/images/home.png)

| The SQL behind a number, re-run as a read-only role | Every data-quality check, with the rows behind it |
|---|---|
| ![The SQL behind net revenue and the Run it yourself result matching it](docs/images/metric-sql.png) | ![Data quality: 99.4%, 58 of 59 checks passed, the score per run and the one warning](docs/images/data-quality.png) |

![The dbt lineage graph from bronze through silver to gold](docs/images/lineage.png)

## Status
**M0–M7 built. The demo is live** at https://insightflow-data-platform.streamlit.app, with Google sign-in on Streamlit Community Cloud and the database on Supabase (US East). How it's deployed, and what went wrong on the first deploy: [docs/deployment.md](docs/deployment.md). M7 adds plain-English questions through Groq's free API; the model only fills in a metric request and never writes SQL ([docs/ai.md](docs/ai.md)). Plan accuracy: **94–98% over three runs on 53 questions, and 12 of 12 on held-out questions** (`make ai-eval`).

- **Sign-in and roles:** Google sign-in, or a read-only guest visit with no account; reviewer / preparer / owner, enforced in the UI, in each page, and by database roles. The app can't change data or edit its own audit trail. See [docs/auth-and-sharing.md](docs/auth-and-sharing.md).
- **CI:** every push rebuilds everything from scratch, runs all checks and tests, and requires the benchmark to pass 38 of 38.

**The app** (`make app`, then open http://localhost:8501) has these pages:

| Page | What it shows |
|---|---|
| **Home** | Three confidence tiles (metric accuracy, data-quality score, open differences) and row counts per layer |
| **Metrics** | Pick a metric, period, breakdown, filters and comparison. You get the number, a chart, the receipt, the SQL behind it, and **Run it yourself**, which re-runs that SQL as a read-only role and confirms it matches |
| **Ask a question** | A question in plain English becomes a checked metric request; the answer shows how it was read, plus the same receipt, SQL and **Run it yourself**. A number guard checks the AI's sentence |
| **Reconciliation** | Differences between the revenue and margin reports; acknowledge them with a reason; month-end sign-off (a reason is required while differences are open) |
| **SQL sandbox** | Query gold directly: read-only, gold only, 5 s and 1,000-row limits |
| **Layers & lineage** | The dbt lineage graph; browse any table; trace one invoice line from gold back to its raw bronze row and file |
| **Data quality** | All 59 checks, failing rows, quarantine, repairs |
| **Profiling** | Bronze vs silver, column by column |
| **Pipeline runs** | Every run, with gate findings per file |
| **Upload a month** | Gate preview, then the full pipeline |

- **Bronze:** raw rows exactly as received, with lineage, behind a pre-load gate; every column profiled.
- **Silver:** typed and cleaned. Every repair is flagged on its row; bad rows are quarantined with a reason; duplicates and superseded budget rows are set aside. **Nothing is silently dropped:** bronze = silver + quarantine + removed, checked every run.
- **Gold:** a star schema (fiscal calendar from July plus 8 dimensions and 5 fact tables) and a cross-report reconciliation.
- **59 data-quality checks** with results stored per run and a quality score. Current: **99.4%, 58 of 59 passed**. The 1 warning is the planted £49k APAC reconciliation gap in Aug 2026.
- **Metric layer:** 23 governed metrics, each compiled to **one parameterised SQL statement on gold**. Every result has a receipt and a runnable copy of its SQL that gives the same number in psql. Every query is logged.
- **Confidence:** **100% metric accuracy (35 of 35 cases)** against an independent pure-Python calculation on the raw files. A negative-control test proves the benchmark catches a 1p error.
- **AI questions:** the model fills in a strict request form (metric, period, comparison, breakdowns, filters); code checks it against the catalogue and gold before the same compiler runs it. Plan accuracy 94–98% on 53 questions (12 of 12 held out); every should-refuse question refused in the final run, including a prompt injection.
- **Tests:** 124 passing (unit, plus end-to-end runs on throwaway databases).

Read more:
- [docs/ai.md](docs/ai.md): AI questions: the request form, the checks, the number guard, plan accuracy
- [docs/interview-pack.md](docs/interview-pack.md): the story, demo script and answers to likely questions
- [docs/deployment.md](docs/deployment.md): the hosted demo (Supabase + Streamlit Community Cloud)
- [docs/scaling.md](docs/scaling.md): what changes as data, users and customers grow
- [docs/auth-and-sharing.md](docs/auth-and-sharing.md): sign-in, roles and sharing
- [docs/confidence.md](docs/confidence.md): how we know the numbers are right
- [docs/metric-layer.md](docs/metric-layer.md): metric definitions and compiler rules
- [docs/data-quality.md](docs/data-quality.md): every check
- [docs/lineage.md](docs/lineage.md): the lineage diagram

## The sample company and its data
Harbourline Components Ltd (fictional). Each month, five owners send a row-level report:

| File | Owner | Rows (Jul 2024–Sep 2026) |
|---|---|---|
| `revenue_invoices.csv` | Priya N. (Revenue) | 12,100 |
| `margin_report.csv` | Tom B. (Margins) | 12,065 |
| `operations_monthly.csv` | A. Shah (Operations) | 216 |
| `expenses_ledger.csv` | Lena K. (Cost control) | 3,215 |
| `budget_fy.csv` | J. Patel (FP&A) | 180 |

Planted on purpose, for the checks to find:
- **Revenue file problems:** 366 dates in DD/MM/YYYY, 244 amounts written as "£1,234.50", 24 exact duplicates.
- **A reconciliation gap:** Aug 2026 net sales are £708k in the revenue file but £659k in the margin report. The £49k gap is all APAC.
- **Q1 FY27 business stories:**
  - EMEA discounting up 6 points
  - EMEA Hydraulics margin squeeze
  - North America on-time shipping down 11 points
  - APAC freight ×2.3

The fiscal year starts in July (FY27 = Jul 2026–Jun 2027). The files cover Jul 2024–Sep 2026. The backfill stops at Aug 2026, so **the reporting month is Aug 2026**, here and in the live demo; September is kept back as the "new month" for the Upload page.

## Setup (one time)
1. Install **uv**, which manages Python 3.12 and the packages:
   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```
   Then open a new terminal and run:
   ```bash
   uv python install 3.12
   ```
2. Install **Postgres.app** from https://postgresapp.com. Open it and click **Initialize**, then put its command-line tools on your PATH:
   ```bash
   sudo mkdir -p /etc/paths.d && echo /Applications/Postgres.app/Contents/Versions/latest/bin | sudo tee /etc/paths.d/postgresapp
   ```
3. In a new terminal, from this folder:
   ```bash
   make setup && make doctor
   ```

## Common commands
Run from this folder. Postgres.app must be open.

| Command | What it does |
|---|---|
| `make doctor` | Checks uv, Python 3.12, and the Postgres client and server |
| `make db-init` | Creates the `insightflow` database (if needed) and applies `sql/migrations/` |
| `make generate` | Writes the backfill (Jul 2024–Aug 2026) to `data/sources/` and the Sep 2026 "new month" drop to `data/drops/2026-09/` |
| `make load` | Loads `data/sources/` into bronze only: gate → raw rows with lineage → column profiles |
| `make pipeline` | The full run: load → dbt builds silver and gold → 59 checks → results, quality score and reconciliation stored |
| `make dq-report` | Data-quality report for the latest run: score, checks by layer, set-aside rows, open differences |
| `make app` | The Streamlit app at http://localhost:8501 |
| `make benchmark` | Checks every metric case against the independent calculation; stores the result |
| `make metric-demo` | Net revenue vs budget by region for the latest month, with receipt and runnable SQL |
| `uv run insightflow metric <ID> --period … --by … --filter … --compare …` | Any metric, any slice (see [docs/metric-layer.md](docs/metric-layer.md)) |
| `make docs` | Interactive dbt documentation with the lineage graph at http://localhost:8080 |
| `make lineage` | Regenerates `docs/lineage.md`, and the graph the hosted app draws (`docs/lineage.dot`), from dbt |
| `make status` | Bronze row counts and the latest load batches |
| `make test` | All tests. Integration tests use a throwaway `insightflow_test` database |

To see bronze yourself:
```bash
psql -d insightflow -c "select _source_row_number, invoice_date, gross_sales, _row_hash from bronze.revenue_invoices where invoice_date like '%/%' limit 5"
```

## Roadmap
| M | Scope | Done when |
|---|---|---|
| M0 | Setup, scaffold, generator, decision log | `make doctor` green |
| M1 | Pre-load gate, bronze loader, bronze profiling | 12,100 revenue rows in bronze; re-loading the same file is skipped |
| M2 | dbt silver/gold, DQ tests, quality score, reconciliation | Row balance passes; the Aug 2026 APAC gap is flagged; lineage graph |
| M3 | Metric layer, SQL compiler, ground truth, benchmark | Benchmark 100% or every miss explained |
| M4 | Streamlit app | Every KPI's "Run it yourself" matches |
| M5 | Google login, roles, CI | A Reviewer can't upload; CI green |
| M6 | Hosted demo (Supabase + Streamlit Community Cloud), interview pack | Public URL with Google login |
| M7 | AI questions via Groq, planning only, never writing SQL | Plan accuracy measured: 94–98%, held-out 12 of 12 |

Details: the approved plan is summarised in `docs/decision-log.md`. The architecture docs grow with each milestone in `docs/`.
