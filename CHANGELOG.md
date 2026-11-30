# Changelog

## 2026-11-30: M0 and M1 complete (database + bronze)
- **Toolchain:** uv 0.13.10, Python 3.12.16, Postgres 19 (Postgres.app). Pinned packages installed and working together: dbt-core 1.10.23, dbt-postgres 1.9.1, psycopg 3.3.9, Streamlit 1.67.0, pydantic 2.14.4. `make doctor` is green.
- **Migrations** (`sql/migrations/001–004`), applied once each and checksum-protected by `insightflow db-init`:
  - 6 schemas: bronze, silver, gold, ops, audit, dq_failures
  - ops tables: pipeline_runs, load_batches, column_profiles, dq_checks, dq_results, reconciliation, metric_catalogue_versions
  - audit tables: app_users, query_log, approvals. Approving with open reconciliation differences needs a reason of at least 10 characters, enforced in the database
  - bronze tables: all text, with lineage columns
  - group roles if_pipeline, if_app and if_readonly
- **Bronze loader** (`ingest/bronze_loader.py`):
  - file fingerprint (sha256); the same content is skipped
  - gate first; a blocked file is recorded with its findings and no rows are loaded
  - `COPY` of raw rows with `_batch_id`, `_source_file`, `_source_row_number`, `_row_hash`, `_extra`
  - bronze column profiles into `ops.column_profiles`
  - one transaction per file, under an advisory lock
- **CLI:** `insightflow db-init | generate | load | status`. Makefile targets to match; it also finds uv and Postgres.app without PATH changes.
- **Loaded backfill:** 26,765 bronze rows across 5 tables. Revenue gate = warn (359 DD/MM dates, 233 "£" amounts, 23 duplicates; the rest of the planted issues fall in the Sep 2026 drop). A re-run skipped all 5 files.
- **Tests:** 25 passing.
  - 7 new integration tests on a throwaway database: migrations idempotent; bronze columns match the specs; backfill counts and lineage; re-load skipped; Sep drop as a new batch (revenue reaches 12,100); a blocked file recorded but not loaded; runs recorded.
  - Lint clean (ruff, Python 3.12 syntax).

## 2026-11-30: M1 started (pure-Python parts, while setup is pending)
- `ingest/source_specs.py`: the expected shape of each of the 5 source reports: required columns, date column, numeric columns, key, owner.
- `ingest/gate.py`: the pre-load gate. It **blocks** files of the wrong shape:
  - an empty or unknown file
  - missing required columns
  - a summarised (month-column) report
  - an unparseable date column or a non-numeric amount column
  - a column more than 90% empty

  It **warns** about problems silver will fix: mixed or ambiguous date formats, currency text, duplicates, mostly-empty or extra columns.
  - On the generated files, the revenue file gets **warn** with exactly the planted issues: 366 DD/MM dates (135 ambiguous), 244 "£" amounts, 24 duplicates. The other four **pass**.
- `profiling/profiler.py`: profiles each column's inferred type (date ≥90%, number ≥95%), missing %, distinct count, min/max, top values and pattern counts. It feeds `ops.column_profiles`.
- 11 new tests (18 in total), all passing on Python 3.9.
- **Still blocked:** uv/Python 3.12 and Postgres aren't installed, so the bronze loader, migrations and `make doctor` are pending.

## 2026-11-30: M0 started
- New project, separate from the InsightFlow AI prototype (left unchanged; reference docs copied to `docs/context/`).
- `src/insightflow/generator/source_reports.py`: Python port of the alpha's sample-data generator.
  - Verified identical to the alpha: 12,100 / 12,065 / 216 / 3,215 / 180 rows; 366 DD/MM dates, 244 "£" amounts, 24 duplicates; Aug 2026 APAC reconciliation gap of £49,381.
  - Adds a backfill/new-month split (`--through 2026-08`, `--month 2026-09`) for the upload demo.
- 7 generator tests (pass on Python 3.9 and pytest).
- Scaffold: `pyproject.toml` (Python 3.12, psycopg 3, dbt-core/dbt-postgres, Streamlit, pydantic), Makefile, `.env.example`, `.gitignore`.
- Decision log DEC-001 to DEC-008.
- **Not done yet:** Python 3.12 and Postgres aren't installed, so `make setup` and `make doctor` haven't run. Dependency pins are unverified.
