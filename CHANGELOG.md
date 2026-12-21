# Changelog

## 2026-12-21: Fixes after the first pause, and dark screenshots
- **Headline cards:** values scale with their card, so "100.0%" is no longer cut to "100...." on narrower windows.
- **Quality score chart:** the axis ran to 1,000,000, because Postgres decimals reached the chart as text. All charts now send numbers, and this one has a fixed 0–100 axis.
- **Lineage graph on the hosted app:** it showed "Run the pipeline once…" because that server had never run dbt. It now falls back to a committed snapshot (`docs/lineage.dot`, written by `make lineage`); a test fails if the snapshot is out of date.
- **Keep-alive:** Supabase paused the database despite one read twice a week. `keep-alive.yml` now makes three reads, four times a day; the duplicate `keep-db-awake.yml` is removed. The docs no longer say pausing is prevented, only made less likely.
- **README:** dark-theme screenshots, the test count, and the reporting month (Aug 2026).

## 2026-12-10: Dark glass theme
- **Theme** (`.streamlit/config.toml`): near-black canvas, charcoal panels, one poppy-orange accent (`#FF5F1F`), Inter and JetBrains Mono, warm table headers, and chart palettes to match.
- **Glass styling** (`app/theme.py`): frosted sidebar, header, cards, forms, tabs, buttons and inputs over a slowly drifting orange light; menu icons in glass tiles; a section label and orange rule above each page title; cards rise in on load and lift on hover (off for anyone who prefers reduced motion).
- **Logo:** InsightFlow AI, three data lines flowing into an AI spark (`app/static/`), in the sidebar, browser tab and sign-in card.
- **Menu icons:** Material icons instead of emoji.
- **Sign-in screen:** a centred glass card with the logo, feature chips and the two buttons.
- **Sidebar:** a profile card with avatar, role badge and how you got in (Google, guest or local).
- **Headline cards** with icons on Home, Data quality, Reconciliation, Pipeline runs and Profiling (`lib.kpi_cards`).
- **Charts** (`app/charts.py`): orange gradient trends and bars, grouped bars on Reconciliation, quiet axes.
- **Receipt** as a tidy definition list; SQL highlighted in theme colours; **Run it yourself** is the main orange button; the Ask page explains its three steps.
- **Lineage graph** in dark colours, layers told apart by outline.

## 2026-12-08: A tidier sign-in screen
- **Sign-in screen no longer lists page files.** Streamlit automatically lists every file in a folder named `pages/` until `st.navigation` runs. The sign-in screen stops before that, so its sidebar showed raw names (admin, upload, ask, …). Nothing was exposed: opening those links without signing in led back to sign-in.
- **Fix:** the page files moved from `app/pages/` to `app/views/`, which Streamlit doesn't list. The menu after sign-in, and for guests, is unchanged.
- The Ask page is now included in the app smoke tests (120 tests in all).

## 2026-12-07: M7 AI questions (Groq)
- **Ask a question page:**
  - A plain-English question becomes a metric request, filled in by Groq's `openai/gpt-oss-120b` under a strict JSON schema.
  - Code checks the request (catalogue metric, period grammar, filter values that exist in gold, the compiler's rules) before the same compiler as the Metrics page runs it.
  - The answer shows "How I read your question", plus the shared receipt, SQL and **Run it yourself** view, which was moved into `app/result_view.py`.
- **Number guard:** the model's one- or two-sentence answer may only use numbers from the result, exactly or rounded. Otherwise it's replaced by a template sentence, and the rejection is logged.
- **Limits and audit:**
  - 15 questions per session, a daily cap (`AI_DAILY_LIMIT`, default 200), and 300 characters per question
  - plain messages when Groq's rate limit is hit or the key is rejected
  - migration 009 adds `audit.ai_log`, which the app can append to but not change
- **Plan accuracy:** `make ai-eval` runs 53 questions (41 tuning, 12 held out) from `evaluation/ai_questions.yaml` and writes `evaluation/results/ai_eval.json`.
  - With the first prompt: 75%, and 8 of 12 held out.
  - After general prompt rules for "last month", trend vs period, and count vs rate: 94–98% over three runs, and 12 of 12 held out every time.
- **Actuals cut:** a period past the reporting month is cut there for actuals, and the cut is shown, so a part-year is never compared with a full year.
- **Example questions** ask straight away when clicked.
- 30 new tests (119 in all). They use a scripted model, so CI needs no key.

## 2026-12-06: Guest access and screenshots
- **Look around as a guest:** the sign-in screen offers a read-only Reviewer session with no Google account, so a portfolio visitor never meets a sign-in wall. Guests can't upload, acknowledge, approve or manage users; visits are logged as `guest_visit`. `GUEST_ACCESS = false` in the secrets turns it off. 9 new tests (89 in all).
- **Screenshots** of Home, the SQL behind a metric, data quality, the lineage graph and the sign-in screen, in `docs/images/` and the README.

## 2026-12-06: M6 live
- **Live:** https://insightflow-data-platform.streamlit.app, with Google sign-in on Streamlit Community Cloud and Supabase Postgres in East US, seeded by `seed-hosted.yml`. Home shows 99.4% quality (58 of 59), 35 of 35 metric accuracy and 1 open difference, matching CI.
- **Fixes found on the first deploy** (details in `docs/deployment.md`):
  - Google sign-in needed `httpx`: the dependency is now `streamlit[auth]` (#4).
  - The database pool is kept per address, so a changed secret takes effect without a reboot, and the error names the host it tried (#5).
  - A hosted app with sign-in but no top-level `DATABASE_URL` now stops with a plain message, including when the line sits under `[auth]`, instead of waiting 30 seconds on localhost. 5 new tests (80 in all).
  - CI's secret scan can read pull requests, so it works on PRs as well as pushes (#3).
- **`scripts/check_secrets.py`:** checks a secrets file before it's pasted into Streamlit (valid TOML, all 7 values, curly quotes, invisible characters, placeholders, URL shapes) without printing values. `.streamlit/hosted-secrets.toml` is gitignored.
- **Region:** the docs now recommend East US for Supabase, next to Streamlit's servers.

## 2026-12-01: M6 hosting ready (deploy pending your accounts)
- **Supabase-compatible database setup:**
  - **Migration 008:** the migrating login is granted membership of the three group roles. Supabase's `postgres` login isn't a superuser, so `SET ROLE` needs it.
  - **Migration 007 amended:** a superuser-only grant on `information_schema` was removed. It was redundant (DEC-019).
- **Rehearsal:** a local Postgres where the login has `CREATEROLE` but isn't a superuser, like Supabase. Results:
  - migrations, backfill pipeline (99.4%, 58 of 59), September load, benchmark **38 of 38**
  - role checks: `if_app` can't delete audit rows; `if_readonly` can't see `ops`
  - the full test suite: **75 passed**
- **Hosted app:**
  - The database URL from Streamlit secrets is also handed to the pipeline and dbt, so the Upload page writes to the hosted database.
  - `src/` is put on the path if the host doesn't install the package.
  - **Upload page:** "Use the sample September 2026 files" generates the demo month in the app, so interviewers don't need files.
- **Workflows:**
  - `seed-hosted.yml` (manual): migrations → backfill pipeline → benchmark, against `SUPABASE_DB_URL`.
  - `keep-alive.yml`: twice a week.
  - CI actions moved off the deprecated Node 20 versions: checkout v7, setup-uv v10.4.0, upload-artifact v7, gitleaks v3.
- **Docs:**
  - `docs/deployment.md`: architecture, steps, limits, rehearsal, rollback.
  - `docs/scaling.md`: triggers and changes for data, orchestration, users, tenants and governance.
  - `docs/interview-pack.md`: story, diagram, demo script, answers, numbers.
  - DEC-018 and DEC-019.
- **Not done yet:** the live deploy. It needs your Supabase project, `gh secret set SUPABASE_DB_URL`, a Google OAuth client and a Streamlit Cloud app.

## 2026-11-30: M5 complete (sign-in, roles, audit, CI)
- **Google sign-in** (`app/auth.py`): Streamlit `st.login("google")` / `st.user` / `st.logout` when `[auth]` secrets exist. Otherwise local mode, labelled in the sidebar, with the role from `INSIGHTFLOW_ROLE`.
- **Roles** (`src/insightflow/auth/roles.py`): reviewer / preparer / owner.
  - Provisioning on first sign-in (`OWNER_EMAILS` become owners).
  - Owner-only role management with guards: the only owner can't demote or remove themselves, and e-mails are validated.
  - Events in `audit.app_events`.
- **App gating:**
  - Upload appears only for preparers and owners.
  - The new **Users & activity** page (owners) shows users, role changes, the app activity log and metric query log.
  - Reconciliation acknowledge and approve are hidden for reviewers, with a read-only notice.
  - Pages re-check roles themselves.
- **Database guard** (migration 007): the app reads in read-only transactions as `if_app` and writes as `if_app`. `if_app` can read the layers, insert audit and approvals, update acknowledgements and manage users, but **can't change data or update/delete the audit trail**.
- **CI** (`.github/workflows/ci.yml`): fresh Postgres 17 → lint → migrations → generate → pipeline → tests → Sep load → benchmark → dbt docs → artifacts; plus a gitleaks secret scan. The same sequence was run locally on a fresh database: **99.4% quality, benchmark 38 of 38**.
- **Tests:** 75 passing. New:
  - roles: provisioning, guards, the permission matrix
  - the database guard: the app role can't insert into gold, tamper with or delete audit rows, create tables or overwrite reconciliation values; the read-only role is gold-only
  - the app as a reviewer (read-only) and as an owner (Admin page)
- Replaced the deprecated `use_container_width` with `width="stretch"`.
- **Docs:** `docs/auth-and-sharing.md` (roles, enforcement and the Google OAuth setup steps); `.streamlit/secrets.toml.example`; DEC-016 and DEC-017.
- **Not done yet:**
  - a real Google sign-in (needs your Google Cloud OAuth client)
  - the first CI run on GitHub (needs the repo pushed)

## 2026-11-30: M4 complete (Streamlit app)
- **`app/`:** 9 pages: Home, Metrics, Reconciliation, SQL sandbox, Layers & lineage, Data quality, Profiling, Pipeline runs, Upload a month. Shared helpers are in `app/lib.py` (a connection pool, and read-only execution as `if_readonly` with a timeout). The theme is in `.streamlit/config.toml`; `make app` starts it.
- **Metrics page:** a KPI with a coloured change, a chart and table, the receipt, the runnable SQL (with a copy button) plus the parameterised form, and **Run it yourself**, which re-executes the SQL as `if_readonly` and checks every value matches.
- **Reconciliation:** acknowledge with a reason (at least 10 characters); month-end sign-off writes to `audit.approvals`, and the database CHECK constraint enforces the reason.
- **SQL sandbox:** single SELECT/WITH only; the read-only gold role is the real guard; 5 s timeout; 1,000 rows.
- **Layers:** the dbt lineage graph (Graphviz, from the manifest), a table browser, and tracing one invoice line through gold → silver (with repairs) → bronze (raw, file + row number, duplicates).
- **Tests:** 15 headless app tests (Streamlit AppTest) on a throwaway database:
  - every page renders
  - the tiles show the right values
  - the Metrics value is £707,951.16 and Run it yourself matches
  - budget-by-product is refused
  - the sandbox refuses bronze and DELETE
  - sign-off without a reason is blocked
  - regression tests for two display bugs
- **68 tests passing**; lint now also covers `app/` and `evaluation/`.
- **Found by looking at the app in a browser and fixed:**
  - a caption showing "pandas…iLocIndexer object" (a column named `at`)
  - a green up-arrow on a −7.7% variance (Streamlit reads the arrow from an ASCII "-", not "−")
  - a pandas `.flags` name clash on the Layers page
  - Decimal values in the reconciliation chart
- **Not yet done in the browser:** the September upload through the file picker. The same pipeline path is covered by the end-to-end tests, and the Upload page renders and runs the gate.

## 2026-11-30: M3 complete (metric layer, visible SQL, confidence benchmark)
- **`metrics/catalogue.yml`:** 23 governed metrics over 5 gold facts, using a closed set of formula types (aggregate, ratio, difference) and budget targets. Validated with pydantic: unknown facts and parts, cycles, non-budget targets and unknown types are rejected. Content-versioned in `ops.metric_catalogue_versions`.
- **`metrics/periods.py`:** months, ranges, Q1 FY27, FY26, fytd, latest, current/last quarter, last 12 months. Fiscal year from July; resolved dates always shown.
- **`metrics/compiler.py`:** one parameterised SQL statement per request.
  - Identifiers come only from the catalogue; values are bound.
  - Ratio of totals with NULLIF.
  - Comparisons: prior period, prior year and target, with month keys aligned.
  - Budget comparisons only by month and region.
  - Plain-English refusals.
- **`metrics/service.py`:** read-only execution with a timeout; a receipt (definition, formula and components, gold tables, source files, period, filters, comparison, rows used, SQL plus runnable SQL, catalogue version, pipeline run, quality score); `audit.query_log`.
- **CLI:** `insightflow metric …` and `insightflow benchmark`; Make targets `benchmark` and `metric-demo`.
- **Migration 006:** `ops.benchmark_runs`.
- **Confidence benchmark:**
  - `evaluation/ground_truth.py` is pure Python on the raw CSVs, with no shared code.
  - 38 cases in `evaluation/metric_cases.yaml`.
  - The benchmark refuses to run if the database holds different files.
  - **Local result: 100%, 35 of 35 cases (186 values), 3 skipped** until Sep 2026 is loaded. **In tests with Sep loaded: 38 of 38.**
- **Checked by hand:** the runnable SQL pasted into psql returns the identical value (£707,951.16, 426 rows for Aug 2026 net revenue).
- **Tests:** 53 passing. New:
  - unit tests for the catalogue, periods, compiler safety rules (injection, budget by product refused) and formatting
  - integration tests: the benchmark incl. Sep, mismatched-data refusal, planted scenarios, "run it yourself" as `if_readonly` (bronze access refused), audit log, idempotent re-runs, and a **negative control: 1p of sabotage in gold fails the benchmark**
- **Corrected expectation:** APAC freight in Aug–Sep 2026 is +76.5% year on year, not 2.3×. Each posting is ×2.3, but the number of postings varies.
- **Docs:** `docs/metric-layer.md`, `docs/confidence.md`, DEC-014 and DEC-015.

## 2026-11-30: M2 complete (silver, gold, data quality, reconciliation)
- **Migration 005:** SQL parsing functions `silver.parse_date_mixed`, `silver.parse_money`, `is_dmy_date` and `is_currency_text`. They return NULL instead of erroring.
- **dbt project** (`dbt/insightflow`, no external packages):
  - **Silver:** 5 typed models with `_dq_flags`; `slv_quarantine` (reason codes plus raw values); `slv_removed_rows` (duplicates, superseded budget rows); budget latest-batch-wins.
  - **Gold:**
    - `dim_date` (fiscal year from July: Jul–Sep 2026 = Q1 FY27)
    - dimensions for region, product, customer, channel, department, expense category, warehouse and budget line
    - facts `fct_sales_line`, `fct_margin_line`, `fct_operations_monthly` (headcount semi-additive), `fct_expense`, `fct_budget_monthly`
    - `recon_net_sales_monthly`
  - **59 tests:** unique / not-null / relationships, business rules, row-count balance, missing months, quarantine and reconciliation. Failing rows are stored in `dq_failures`.
- **`insightflow pipeline`:** one locked, recorded run: gate + bronze load → dbt build → results into `ops.dq_results` + quality score → reconciliation into `ops.reconciliation` (acknowledgements carry forward only when the difference is unchanged) → silver profiles.
- **`insightflow dq-report`, `insightflow lineage`** (writes `docs/lineage.md`), and Make targets `pipeline`, `dq-report`, `lineage`, `docs`.
- **Result on the backfill:** quality score 99.4%, 58 of 59 checks passed, 1 warning (the planted Aug 2026 APAC gap of £49,381.08), 0 failed. 11,659 bronze revenue rows = 11,636 silver + 23 duplicates.
- **Tests:** 35 passing.
  - 5 new end-to-end pipeline tests: backfill, fiscal calendar, acknowledgement carry-forward, the Sep 2026 drop, and deliberately bad rows quarantined with the right reasons while the balance still holds.
  - 5 quality-score unit tests.
- **Docs:** `docs/data-quality.md` (every check and why), `docs/lineage.md`, decisions DEC-011 to DEC-013.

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
