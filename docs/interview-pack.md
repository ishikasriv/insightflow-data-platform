# Interview pack

One page to prepare from and demo from. Every number here is measured and re-checked by CI on every push. Pair it with the live app: https://insightflow-data-platform.streamlit.app (see [deployment.md](deployment.md)).

## The one-minute story
- **The problem:** finance teams already collect monthly spreadsheets from five report owners, and arguments start when two reports disagree or nobody can say where a number came from.
- **InsightFlow Data Platform** turns those files into **numbers you can verify**:
  - raw files land unchanged in **bronze** with lineage
  - **silver** types and cleans them, flags every repair and accounts for every row
  - **gold** is a star schema
  - every metric is compiled from one governed definition into **one SQL statement that the user can see and re-run**
- **Confidence** is three measured numbers: metric accuracy against an independent calculation, a data-quality score, and open reconciliation differences.

The earlier **InsightFlow AI** prototype is the product story (UX, receipts, AI-guarded answers). This is the data story behind it.

## Architecture
```mermaid
flowchart LR
  F[5 monthly CSVs<br/>revenue · margin · ops · expenses · budget] --> G{Pre-load gate<br/>shape, required columns}
  G -->|pass / warn| B[(bronze<br/>raw text, append-only<br/>batch, file, row no., hash)]
  G -->|block| X[recorded, not loaded]
  B --> P1[profile] --> S[(silver<br/>typed, repaired + flagged)]
  S --> Q[(quarantine<br/>reason code)]
  S --> R[(removed<br/>duplicates, superseded)]
  S --> D[(gold<br/>star schema, fiscal year from July)]
  D --> RC[reconciliation<br/>revenue vs margin]
  D --> M[metric layer<br/>catalogue.yml → compiler → 1 SQL]
  M --> A[Streamlit app<br/>number + receipt + SQL + Run it yourself]
  T[59 dbt checks] -.-> S & D
  BM[benchmark<br/>independent pure Python on raw CSVs] -.-> M
```
More detail:
- [lineage.md](lineage.md): the dbt graph
- [data-quality.md](data-quality.md): every check
- [metric-layer.md](metric-layer.md): the compiler rules

## Demo script (about 8 minutes)
1. **Home:** the three confidence tiles. "This is my answer to *how confident are you*: three measured numbers, not a made-up percentage."
2. **Metrics:** Net revenue vs budget by region, Q1 FY27. Open **the SQL**: one statement on gold, readable by a finance person (`WHERE region = 'EMEA'`). Then click **Run it yourself**: the SQL is re-run as a read-only role that can only see gold, and every value matches.
3. **Reconciliation:** the planted £49,381 APAC gap in Aug 2026 (revenue report £708k vs margin report £659k). It's a warning, not a failure: a business question for the report owners. Try to approve the month: you can't without a written reason, and the database itself refuses it.
4. **Layers & lineage:** trace one invoice line from gold back to its silver row, its bronze row, the original file and row number.
5. **Data quality:**
   - 59 checks, 58 pass (the one warning is the gap above).
   - Show the quarantine and the repairs: 366 DD/MM dates and 244 "£1,234.50" amounts fixed and flagged, and 24 exact duplicates removed and counted.
6. **Upload a month** (as owner):
   - Choose "Use the sample September 2026 files" and look at the gate result.
   - Run the pipeline: bronze → silver → gold → checks → reconciliation in about a minute.
   - Uploading the same files again is skipped by fingerprint.
7. **SQL sandbox:** try `DELETE FROM gold.fct_sales_line`. The app refuses it, and even if it didn't, the role can't write.

## Questions and answers

**"What's the confidence rate?"**
"Three numbers, each measured on every change:
- **Metric accuracy:** 38 of 38 benchmark cases match an independent pure-Python calculation on the raw files, about 200 values to a tenth of a penny. It refuses to run unless both sides read exactly the same files (sha256), and a negative-control test proves it catches a 1p error.
- **Data quality:** 99.4% (58 of 59 checks). Error checks weigh 3, warnings 1, always shown with the plain count.
- **Reconciliation:** one open difference, the planted APAC gap.

The honest limit is that I wrote both sides of the benchmark, so a misunderstood definition could be shared. I reduce that by writing definitions first in plain English, and I say it rather than hide it."

**"How do you know a number is right?"**
"Every number has a receipt:
- definition and formula
- tables and source files
- period, filters and rows used
- the pipeline run and its quality score
- the catalogue version
- the exact SQL

You can copy the SQL into psql or press Run it yourself and get the same answer. The user doesn't have to trust me; they can check."

**"How is it deployed?"**
"Streamlit Community Cloud for the app, Supabase Postgres for the database, Google sign-in. GitHub Actions rebuilds everything from scratch on every push against a fresh Postgres 17:
- lint
- migrations
- pipeline and its 59 checks
- 124 tests
- benchmark 38 of 38
- a secret scan

Seeding the hosted database is a manual workflow, and a keep-alive job makes a free-tier pause less likely. It isn't a guarantee: the first version ran too rarely and the database was paused once, so in production I'd pay for a plan that doesn't pause. Before deploying I rehearsed on a Postgres where the login isn't a superuser, like Supabase's, which caught two permission problems before anyone saw them.

The real deploy still hit eight problems, and each fix is now in the repo. Two I'd mention:
- **Sign-in returned 'Internal Server Error'.** I reproduced it locally and the traceback said `No module named 'httpx'`: Streamlit's sign-in needs it, and it wasn't installed.
- **The app tried localhost** because a secret was pasted under the wrong heading. The app now refuses to guess and says exactly where the line must go."

See [deployment.md](deployment.md).

**"How would you scale it?"**
"In order, each with a trigger:
1. Incremental dbt models keyed on the bronze batch, then monthly partitions.
2. Then a columnar warehouse; dbt makes that mostly an adapter change.
3. Dagster for orchestration and backfills.
4. A result cache keyed by catalogue version and pipeline run (both already on every receipt).
5. A read replica, and the pipeline moved to a background worker.
6. For multiple customers, schema-per-tenant first, then row-level security."

See [scaling.md](scaling.md).

**"How do users log in, and how do you share it?"**
"Google sign-in, so there are no passwords to manage. Anyone who signs in is a read-only reviewer; owners promote people to preparer (upload, acknowledge, approve) or owner (manage users). It's enforced in three places: navigation, each page, and database roles. The app's queries run as a role that can't change data or edit its own audit trail, and the sandbox runs as a role that can only read gold. To share, I send the link: interviewers sign in with Google, or look around as a read-only guest with no account." See [auth-and-sharing.md](auth-and-sharing.md).

**"Why medallion?"**
"Because 'where did this number come from?' needs an answer at each step:
- **Bronze** is what the owner actually sent, untouched.
- **Silver** is where fixes happen, each one visible.
- **Gold** is the only place metrics read from.

The rule bronze = silver + quarantine + removed is an error-level check, so a row can never silently disappear."

**"Why dbt, and why no dbt packages?"**
"Versioned SQL, tests and lineage out of the box, and the warehouse stays portable. There's one small in-repo generic test instead of a package, so builds need no internet and every rule is readable in the repo."

**"What does the AI do, and why doesn't it write SQL?" (M7)**
"The model fills in a form, not a query. Groq's strict JSON schema means it can only return a metric id from the catalogue, a period, a comparison, breakdowns and filters, or 'not answerable' with a reason. Code then checks that the period resolves, that every filter value really exists in gold, and that the compiler accepts the request; only then does the same compiler as the Metrics page write the SQL. The model's second job is one sentence about the result, and a number guard throws that sentence away if it contains any number that isn't in the result. The page shows how the question was read, so a wrong reading is visible, and every question and plan is logged. LLM-written SQL can't be governed or benchmarked; a plan over a fixed catalogue can, so I measure plan accuracy: 94–98% on 53 questions, including 9 that must be refused. I kept 12 questions back from tuning; they went from 8 to 12 of 12, so the prompt rules generalise. And because a period past the last closed month would compare a part-year with a full year, code cuts it and says so." See [ai.md](ai.md).

**"What would you do differently?"**
- Hand-check five anchor values in a spreadsheet, a reviewer who didn't write either side (not done yet).
- Surrogate keys and dimension history once names can change.
- Per-user database identity instead of one app login switching roles.

## Numbers to remember
| | |
|---|---|
| Source rows (Jul 2024–Sep 2026) | revenue 12,100 · margin 12,065 · ops 216 · expenses 3,215 · budget 180 |
| Planted issues | 366 DD/MM dates · 244 currency-text amounts · 24 duplicates · £49,381.08 APAC gap (Aug 2026) |
| Checks | 59 (error + warn) · quality 99.4% |
| Metrics | 23 governed, each one SQL statement |
| Benchmark | 38 of 38 (35 of 35 before September is loaded) |
| Tests | 124 |
| AI plan accuracy | 94–98% on 53 questions over three runs · held-out 12 of 12 (was 8 of 12 before tuning) |
| Fiscal year | starts July: FY27 = Jul 2026–Jun 2027 |
