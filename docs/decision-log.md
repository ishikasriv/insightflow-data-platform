# Decision Log: InsightFlow Data Platform

The InsightFlow AI prototype's decisions (its DEC-001 to DEC-024) are in `docs/context/alpha-decision-log.md`. Its product rules still apply here unless a decision below changes them:
- receipts for every number
- vs-budget comparisons only on dimensions the budget has
- approving with open reconciliation differences needs an acknowledgement (alpha DEC-024)

---

## DEC-001: A separate project; the prototype stays frozen
- **Date:** 2026-11-30 · **Status:** ✅ Decided by the owner
- **What:** build the data platform in a new folder and repo. The InsightFlow AI repo and its published claude.ai artifacts are not modified. Docs are copied into `docs/context/` for reference.
- **Why:** mentor feedback (a senior PM in AI/BI analytics) was that the prototype shows product thinking but not technical depth. Data and technical PM roles need evidence of how data becomes a trusted number. The prototype remains the product story; this repo is the data story.

## DEC-002: Medallion architecture on Postgres
- **Date:** 2026-11-30 · **Status:** ✅ Decided by the owner
- **What:**
  - **Bronze:** raw, all-text, append-only, with lineage columns.
  - **Silver:** typed, cleaned, de-duplicated, with quarantined rows and their reasons.
  - **Gold:** a star schema plus metric definitions.
  - Postgres.app locally; Supabase Postgres for the hosted demo.
- **Alternatives:** a DuckDB file (simpler, but no logins or multi-user story); Snowflake or BigQuery (overkill and costly for this size).
- **Trade-off:** Postgres isn't a columnar warehouse. That's fine at ~30k rows, and the scale path is in `docs/scaling.md` (M6).

## DEC-003: dbt for silver/gold transformations and data quality tests
- **Date:** 2026-11-30 · **Status:** ✅ Recommended in the approved plan
- **What:** dbt-core with dbt-postgres. Results are parsed from `run_results.json` into `ops.dq_results` per pipeline run, then a quality score is calculated: error checks weigh 3, warnings weigh 1, always shown next to "n of m passed".
- **Why:** the industry standard. You get versioned SQL, tests and a lineage graph for free, and the warehouse stays portable.

## DEC-004: Streamlit for the app
- **Date:** 2026-11-30 · **Status:** ✅ Decided by the owner
- **Why:** Python only, fastest to demo, common in data teams.
- **Trade-off:** less polished than Next.js. The prototype already covers the polished product UX.

## DEC-005: Pipeline first; AI questions later via the Groq free API
- **Date:** 2026-11-30 · **Status:** ✅ Decided by the owner ("pipeline first, AI after"; "we will also use a groq free api")
- **What:** M1–M6 build the pipeline, metric layer, app and deployment with no LLM. M7 adds plain-English questions using **Groq's free API**, behind an `LLMProvider` interface. The design is unchanged from the prototype:
  - the LLM returns a structured plan
  - a validator checks the plan
  - the same SQL compiler runs it
  - a number guard checks every number in the wording
  - **the LLM never writes SQL**
- **Why Groq:** free to use, so the demo costs nothing.
- **Trade-offs, to check at M7:**
  - free-tier rate limits
  - which models are available
  - support for JSON/structured output
  - Groq's data-handling terms (only synthetic data and aggregates are sent)
- Swapping provider (e.g. to Claude) is a configuration change plus a benchmark run.
- **Supersedes:** for this project only, the prototype's DEC-013 choice of Claude.

## DEC-006: Synthetic data = the prototype's five source reports, ported to Python
- **Date:** 2026-11-30 · **Status:** ✅ Done
- **What:** `generator/source_reports.py` reproduces the alpha's JavaScript generator exactly (seed 20261125): same rows, same planted issues, same reconciliation gap. It adds a backfill / new-month split for the upload demo.
- **Why:** demos and interview answers stay consistent across both projects. The five-report setup is what makes bronze → silver → gold and reconciliation meaningful.
- **Note:** the prototype's 64-question benchmark targets a different dataset (its star schema, seed 42), so M3 builds a new independent ground truth for these files.
- **Resolved open point:** `invoice_no` is unique per invoice line (apart from the 24 deliberate duplicates). It is the line key.

## DEC-007: Login with Streamlit's built-in Google sign-in (OIDC)
- **Date:** 2026-11-30 · **Status:** ✅ Recommended in the approved plan (verify the API at M5)
- **What:**
  - Roles (Owner, Preparer, Reviewer) live in `audit.app_users`.
  - Any other Google user signs in as a read-only Reviewer.
  - Roles are enforced in the app and by database grants.
- **Alternative:** Supabase Auth. Rejected because magic-link and OAuth redirects need custom components in Streamlit.

## DEC-009: Bronze design: all-text, append-only, fingerprinted
- **Date:** 2026-11-30 · **Status:** ✅ Built (M1)
- **What:**
  - Every business column in bronze is `text`, exactly as received.
  - Each row carries lineage: batch, file, row number, an md5 fingerprint of its raw values, and any unknown columns as `_extra`.
  - Files are fingerprinted with sha256; identical content is loaded only once.
  - A pre-load gate rejects files of the wrong shape before anything loads. Problems *inside* the data pass through to silver, which fixes or quarantines them with a reason.
- **Why:** bronze must be a faithful record. It's what you go back to when someone asks "is this what the owner actually sent?". Cleaning in bronze would destroy that evidence.
- **Trade-off:** bronze is larger and not queryable as numbers. That's intentional: nobody queries bronze for metrics; gold is the only metric source.

## DEC-010: Local Postgres 19, kept compatible with Supabase
- **Date:** 2026-11-30 · **Status:** ✅ Noted
- **What:** Postgres.app installed Postgres 19 locally. Supabase (the hosted demo, M6) runs an older major version, so the SQL sticks to features available since Postgres 15, and CI (M5) will test against Supabase's version.

## DEC-011: Silver never silently drops a row
- **Date:** 2026-11-30 · **Status:** ✅ Built (M2)
- **What:** every bronze row ends up in exactly one place:
  - **silver**, repaired if needed, with the repair named in `_dq_flags`
  - **quarantine**, with a reason code and the raw values
  - **removed**, as an exact duplicate or a superseded budget row

  The balance rule (bronze = silver + quarantine + removed) is an error-severity test on every run.
- **Also:**
  - **Budget versioning:** the latest batch wins per month × region × line.
  - **Conformed names:** the ledger's `category` becomes `expense_category` (not product category).
  - **Parsing:** done by SQL functions (`silver.parse_date_mixed`, `silver.parse_money`) that return NULL instead of erroring, so one bad value quarantines one row instead of failing the build.
- **Why:** "where did my row go?" always has an answer. That is the core of trusting a number.

## DEC-012: Test severity policy and quality score
- **Date:** 2026-11-30 · **Status:** ✅ Built (M2)
- **What:**
  - **Error** = the data is wrong (keys, relationships, business rules, row balance), so the run fails.
  - **Warn** = it needs a human look (reconciliation gaps, quarantined rows, missing months), so the run succeeds and the issue is flagged.
  - **Quality score** = error checks weigh 3, warnings weigh 1, always shown with "n of m checks passed".
  - **No dbt packages:** a small in-repo `expression_is_true` test, so builds need no internet access and every rule is visible in the repo.
- **Why:** a reconciliation gap is a business question for the report owners, not a pipeline bug. Blocking month-end on it would be wrong; hiding it would be worse.

## DEC-013: Natural keys in gold, readable SQL
- **Date:** 2026-11-30 · **Status:** ✅ Built (M2)
- **What:** gold dimensions use readable natural keys (region name, product name, date) instead of integer surrogate keys.
- **Why:** the "show the SQL" feature is for finance users. `WHERE region = 'EMEA'` is verifiable by a human; `WHERE region_key = 3` isn't. At this size there's no performance cost.
- **Trade-off:** renaming a region would need a data fix. Surrogate keys and slowly changing dimensions are listed in `docs/scaling.md` (M6) as the path at scale.

## DEC-014: Metric layer compiles to one SQL statement, shown to the user
- **Date:** 2026-11-30 · **Status:** ✅ Built (M3)
- **What:**
  - Metrics are defined once in `metrics/catalogue.yml` using closed formula types.
  - Each request compiles to one parameterised statement on gold, run read-only with a timeout.
  - The user sees the statement plus a runnable copy (values inlined) that returns the same number in psql.
  - The breakdown and the total are separate statements, both shown in the receipt.
- **Alternatives:**
  - dbt metrics / a semantic-layer product (MetricFlow, Cube): more capability, but another service and less transparent SQL for a demo.
  - Pre-computed metric tables: fast, but you can't show the exact query behind an arbitrary slice.
- **Why:** "show me the SQL" is how a finance user validates a number. One readable statement over a star schema with natural keys is something they can follow.
- **Trade-off:** each request hits the database; caching is in the scale plan.

## DEC-015: Benchmark method for "confidence"
- **Date:** 2026-11-30 · **Status:** ✅ Built (M3)
- **What:**
  - **Ground truth:** pure Python on the raw files (no shared code), written from `docs/metric-layer.md`.
  - **Cases:** explicit periods, in `evaluation/metric_cases.yaml`.
  - **Tolerances:** £0.005 and 1e-7.
  - **Data check:** sha256 alignment of the files loaded vs the files read.
  - **Unavailable data:** skipped cases are reported as skipped.
  - **Negative control:** a 1p sabotage test.
  - **Results:** stored in `ops.benchmark_runs` and `evaluation/results/latest.json`.
- **Known limit:** the same author wrote both sides. Mitigations: definitions written first, planted scenarios, and hand-checked anchors (to do). This is stated openly.

## DEC-016: Roles enforced in three layers; the app runs as a limited database role
- **Date:** 2026-11-30 · **Status:** ✅ Built (M5)
- **What:**
  - **Roles:** reviewer < preparer < owner, checked in navigation, again in each page, and by the database.
  - **App reads** happen in a read-only transaction as `if_app`.
  - **App writes** (audit events, acknowledgements, approvals, users) also run as `if_app`, which can't modify data or the audit trail.
  - **Pipeline runs** (Upload) are offered only to preparers and owners.
  - **Provisioning:** first sign-in creates a reviewer, or an owner if listed in `OWNER_EMAILS`.
  - **Local mode** (no `[auth]` secrets) is labelled in the sidebar.
- **Why:** an interview demo will be opened by strangers. Read-only by default, with a database that refuses what the UI should never do, is the honest version of "secure".
- **Trade-off:** one database login for the whole app, with roles switched per query. Per-user database logins or row-level security would come with multi-tenancy (see `docs/scaling.md`, M6).

## DEC-017: CI rebuilds everything from scratch on every push
- **Date:** 2026-11-30 · **Status:** ✅ Written (M5). Verified locally with the same commands on a fresh database; the first GitHub run is pending the push.
- **What:** GitHub Actions on a Postgres 17 service container:
  1. lint
  2. migrations
  3. generate data
  4. pipeline (59 checks)
  5. all tests
  6. load Sep 2026
  7. benchmark (38/38 expected)
  8. dbt docs

  Results and the lineage site are uploaded as artifacts. A gitleaks secret scan runs too.
- **Why:** "confidence" should be re-proven by a machine on every change, not claimed once.

## DEC-008: Confidence is three measured numbers
- **Date:** 2026-11-30 · **Status:** ✅ Recommended in the approved plan
- **What:**
  1. **Metric accuracy:** about 36 cases checked against a pure-Python calculator that shares no code with the SQL.
  2. **DQ pass rate and quality score.**
  3. **Reconciliation status:** open and acknowledged differences.
- **Why:** it answers "what's the confidence rate?" with evidence. Shown in the app and in CI; never a made-up blended percentage.

## DEC-018: Hosting on Supabase (session pooler) + Streamlit Community Cloud, seeded by GitHub Actions
- **Date:** 2026-12-01 · **Status:** ✅ Live since 2026-12-06 (Supabase in East US, next to Streamlit's US servers)
- **What:**
  - **App:** Streamlit Community Cloud from `main`, Python 3.12, installed from `uv.lock`.
  - **Database:** Supabase Postgres through the **session pooler** with TLS.
  - **Seeding:** a manual `seed-hosted.yml` workflow runs migrations, the backfill pipeline and the benchmark.
  - **Keep-alive:** `keep-alive.yml` makes a few reads, four times a day, to lower the chance of the free project pausing. *Changed 2026-12-21:* one read twice a week didn't prevent a pause in December.
  - **Secrets:** each in the platform that uses it (Streamlit secrets, GitHub Actions secrets), never in the repo.
- **Why the session pooler:** the direct connection is IPv6-only on the free tier. The transaction pooler breaks per-transaction `SET ROLE`, the pipeline's advisory lock and prepared statements.
- **Alternatives:**
  - Render or Fly for the app: more control, but not free for always-on.
  - Neon for Postgres: also fine; Supabase was in the plan and gives a dashboard for browsing tables.
- **Trade-off:** free tiers sleep and have limited memory. Acceptable for a demo; the move-out path is in `docs/scaling.md`.

## DEC-019: Migration 007 amended once, before any hosted deploy
- **Date:** 2026-12-01 · **Status:** ✅ Done
- **What:** migration 007 granted SELECT on `information_schema` to `if_app`. That grant needs a superuser, and Supabase's login isn't one, so the migration failed in the non-superuser rehearsal. The grant was redundant (those views are readable by every role), so it was removed from 007 rather than undone in a new migration. The local database's recorded checksum for 007 was updated to match; CI and Supabase start from scratch.
- **Also:** migration 008 grants the migrating login membership of `if_pipeline`, `if_app` and `if_readonly`. Since Postgres 16, a non-superuser creating a role gets only the ADMIN option, not the right to `SET ROLE` to it.
- **Why the exception:** the checksum rule exists to stop silent schema drift on databases that matter. No hosted database existed yet, and the edit removes a no-op. From now on, changes go in new migration files.

## DEC-020: The hosted app refuses to guess its database
- **Date:** 2026-12-06 · **Status:** ✅ Done
- **What:**
  - The connection pool is cached per database address, not once per process.
  - When sign-in is configured but there's no top-level `DATABASE_URL` secret, the app stops at once and says what's wrong, including when the line sits under an `[auth]` heading.
- **Why:** on the first deploy, both failures looked the same: the app quietly used the localhost default, which doesn't exist on Streamlit Cloud, and every page waited 30 seconds before a misleading "Is Postgres.app running?" message. A hosted app should never fall back to a local default.
- **Alternative:** require `DATABASE_URL` everywhere. Rejected, because local development relies on the default.

## DEC-021: Guests can look around without signing in
- **Date:** 2026-12-06 · **Status:** ✅ Done
- **What:** the sign-in screen offers **Look around as a guest**, a read-only Reviewer session with no account. `GUEST_ACCESS = false` turns it off.
- **Why:** the demo is shared as a portfolio link. Most visitors won't sign in, and while Google sign-in is in "Testing", only listed test users can. Everything the demo needs to prove (the SQL behind each number, data quality, lineage) is read-only anyway.
- **Risk and mitigation:** anyone can run the SQL sandbox and metric queries. They run as `if_readonly` / `if_app` with the same limits as any reviewer: gold only in the sandbox, a 5 s timeout and a 1,000-row cap; no writes beyond the audit log.
- **Alternative:** publish the Google app so anyone can sign in. Still worth doing, but it keeps a sign-in step between a recruiter and the demo.

## DEC-022: The AI fills in a request form; code checks it; a guard checks its sentence
- **Date:** 2026-12-07 · **Status:** ✅ Done. Plan accuracy 94–98% over three runs on 53 questions; held-out 12 of 12 (see docs/ai.md)
- **What:**
  - Groq's `openai/gpt-oss-120b` returns a metric request under a strict JSON schema: the metric id is an enum of the catalogue, plus the period, comparison, breakdowns, filters, or "not answerable".
  - Code checks it. The period must resolve, filter values must exist in gold, and the compiler must accept the request. Then the same compiler as the Metrics page runs it.
  - A second call writes one or two sentences from the computed facts only. A number guard rejects any number that isn't in the result, and a template sentence replaces it.
- **Why this model:** on Groq it's one of the models that support strict schema output, so a malformed plan can't come back. The Llama models only offer JSON-object mode. It's free within the free tier's limits (about 30 requests a minute and 1,000 a day).
- **Why a form, not SQL:** LLM-written SQL can't be governed, reviewed per metric, or benchmarked. A plan over a fixed catalogue can be checked, shown to the user and measured.
- **Guests can ask:** the demo is a portfolio link. To keep the free key usable, there are per-session and per-day caps and a length limit, and every question is logged.
- **Alternatives:**
  - Let the model write SQL behind a read-only role. Rejected: it would be safe, but the numbers would be ungoverned and unmeasurable.
  - Template-only answers with no model sentence. Kept as the fallback.

