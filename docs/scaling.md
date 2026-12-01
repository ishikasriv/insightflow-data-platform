# Scaling: what changes when this grows

Today's numbers:
- **Data:** about 30k source rows a month across 5 reports, one company.
- **Pipeline:** a full rebuild takes about a minute.
- **Users:** a handful of viewers.

The design choices that matter at scale are already in place:
- an append-only bronze with lineage
- dbt models as versioned SQL
- one compiler between users and the SQL
- metric definitions in one catalogue
- database roles as the real permission boundary

What follows is the order I'd change things in, and what would trigger each change. Nothing is changed before its trigger.

## 1. More data: from rebuild to incremental
| Trigger | Change |
|---|---|
| Rebuild > ~10 min, or millions of rows a month | Make the silver and gold fact models **incremental** in dbt, keyed on bronze `_batch_id` (each run processes only new batches). The row-balance test becomes per-batch. |
| Big fact tables (> ~50M rows) | Partition facts by month (Postgres declarative partitioning). The month filter every metric already has then prunes partitions. Add BRIN indexes on dates. |
| Analytical queries slow even with partitions | Move gold to a **columnar warehouse** (Snowflake / BigQuery / Redshift, or DuckDB/MotherDuck at the small end). dbt makes this a profile and adapter change plus SQL-dialect fixes; the metric compiler's SQL is plain ANSI over a star schema. Bronze can stay as files in object storage (S3/GCS, Parquet). |
| Many sources, or files arriving any time | Land files in object storage, and trigger loads from events instead of uploads. The pre-load gate runs per file as now. |

## 2. More pipelines: orchestration
- **Today:** one Python entry point (`insightflow pipeline`) with an advisory lock.
- **Next: Dagster.** Each layer becomes an asset, dbt models map one-to-one through `dagster-dbt`, and you get schedules, retries, backfills by partition (month) and run history. That replaces `ops.pipeline_runs`, or feeds it.
- **Compared:** Airflow is the safe enterprise default but task-centric. Prefect is lighter. Dagster's asset model matches the medallion layers most naturally.
- **Data-quality results** keep going into `ops.dq_results`, so the quality score and its trend don't depend on the orchestrator.

## 3. More users: the app tier
| Trigger | Change |
|---|---|
| Repeated metric queries | A **result cache** keyed by (catalogue version, pipeline run, request). Both keys are already on every receipt, so a cached answer is invalidated exactly when the data or the definition changes. |
| Heavy reads | A Postgres **read replica** for the app and sandbox; writes (audit, approvals) stay on the primary. Or a materialised monthly cube for the most-used KPIs. |
| Upload/pipeline blocking the UI | Run the pipeline as a **background job** (a queue such as Dagster or a worker), not inside the Streamlit process. The page shows progress from `ops.pipeline_runs`. |
| Hundreds of concurrent users | Move the UI off Streamlit Community Cloud to a container platform (Cloud Run, ECS, Render) behind a load balancer, with **PgBouncer** in front of Postgres. Or rebuild the front end in Next.js with the metric layer as an API. The compiler and receipts are already plain Python, independent of Streamlit. |

## 4. More customers: multi-tenancy
- **Row-level security (RLS):** a `tenant_id` on every table plus policies.
  - **Pros:** one schema, cheap.
  - **Cons:** every query must carry the tenant. The app's per-query `SET ROLE` pattern extends naturally to `SET app.tenant = …` with policies that read it.
- **Schema per tenant:** the dbt project runs once per tenant into its own schemas.
  - **Pros:** strong isolation, easy to delete a tenant.
  - **Cons:** migrations run N times.
- **Database per tenant:** for regulated customers.

**My default:** schema per tenant up to ~100 tenants, then RLS. Finance data customers usually ask "can another company ever see my numbers?", and separate schemas are the easiest answer to explain.

## 5. Security and governance at scale
- **Per-user database identity:** today there's one app login that switches roles per query (DEC-016). At scale I'd:
  - issue short-lived database credentials per user (e.g. via the warehouse's SSO)
  - map Google groups to roles, instead of storing roles in `audit.app_users`
- **Dimension history:** surrogate keys and slowly changing dimensions (type 2) for region and product renames. Today natural keys are a deliberate readability choice (DEC-013).
- **Audit trail:** ship `audit.*` to an append-only store (e.g. a log bucket with object lock) so not even a database owner can rewrite it.
- **Data contracts:** each source report's columns and types become a versioned contract owned by the sender. The pre-load gate already enforces it; at scale a breaking change is negotiated, not discovered.

## 6. What stays the same
These are the parts I'd defend in an interview as scale-proof:
- bronze is raw and append-only
- every repair is flagged and every dropped row accounted for
- metrics are defined once and compiled to one visible SQL statement
- the benchmark proves the numbers against an independent calculation on every change
