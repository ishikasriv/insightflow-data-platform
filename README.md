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

This is the data-engineering rebuild of the [InsightFlow AI](../InsightFlow%20AI) product prototype. That prototype is kept unchanged; its decisions and docs are copied for reference into `docs/context/`.

## Status
**Milestone M0 (in progress).**

Done:
- Project scaffold.
- Python port of the synthetic source-report generator, verified identical to the alpha (same rows, same planted issues), with 7 tests.

Waiting on: the one-time setup below (Python 3.12 via uv, and Postgres).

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

The fiscal year starts in July (FY27 = Jul 2026–Jun 2027). Reporting month: Sep 2026.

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
| Command | What it does |
|---|---|
| `make generate` | Writes the backfill (Jul 2024–Aug 2026) to `data/sources/` and the Sep 2026 "new month" drop to `data/drops/2026-09/` |
| `make test` | Runs the tests |
| `make doctor` | Checks Python 3.12 and the Postgres connection |

Without uv yet, the generator tests run on the Mac's built-in Python:
```bash
PYTHONPATH=src python3 -m unittest discover -s tests -t .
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
| M7 | AI questions via Groq, planning only, never writing SQL | Plan accuracy measured |

Details: the approved plan is summarised in `docs/decision-log.md`. The architecture docs grow with each milestone in `docs/`.
