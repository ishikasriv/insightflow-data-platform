-- Medallion layers plus operational schemas.
--   bronze      raw data exactly as received (all text), append-only, with lineage columns
--   silver      typed, cleaned, de-duplicated, conformed (built by dbt)
--   gold        star schema + metric-ready facts (built by dbt)
--   ops         pipeline runs, load batches, profiles, data-quality results, reconciliation
--   audit       who ran which metric query, users and roles, approvals
--   dq_failures rows that failed dbt tests (dbt --store-failures)
-- Kept compatible with Postgres 15+ (Supabase), although local development runs a newer version.
CREATE SCHEMA IF NOT EXISTS bronze;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;
CREATE SCHEMA IF NOT EXISTS ops;
CREATE SCHEMA IF NOT EXISTS audit;
CREATE SCHEMA IF NOT EXISTS dq_failures;

COMMENT ON SCHEMA bronze IS 'Raw source reports exactly as received: every business column is text; append-only; lineage columns on every row.';
COMMENT ON SCHEMA silver IS 'Typed, cleaned, de-duplicated and conformed data. Repairs are flagged per row; rejected rows go to silver.quarantine.';
COMMENT ON SCHEMA gold IS 'Star schema (dimensions + facts) that every metric query runs against.';
COMMENT ON SCHEMA ops IS 'Pipeline operations: runs, load batches, column profiles, data-quality results, reconciliation.';
COMMENT ON SCHEMA audit IS 'Audit trail: metric queries with their exact SQL, users and roles, approvals.';
