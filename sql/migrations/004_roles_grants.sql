-- Least-privilege database roles. These are group roles (NOLOGIN); the app and pipeline
-- switch to them with SET ROLE, and hosted logins are granted membership (M5/M6).
--   if_pipeline  builds the layers: writes bronze/silver/gold/ops
--   if_app       the Streamlit app: reads gold + ops, writes audit and reconciliation acknowledgements
--   if_readonly  "run it yourself" and the SQL sandbox: reads gold only, nothing else
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'if_pipeline') THEN CREATE ROLE if_pipeline NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'if_app') THEN CREATE ROLE if_app NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'if_readonly') THEN CREATE ROLE if_readonly NOLOGIN; END IF;
END
$$;

-- The pipeline owns the data layers.
GRANT USAGE, CREATE ON SCHEMA bronze, silver, gold, dq_failures TO if_pipeline;
GRANT USAGE ON SCHEMA ops, audit TO if_pipeline;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA bronze TO if_pipeline;
GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA ops TO if_pipeline;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA ops TO if_pipeline;

-- The app reads results and records audit events.
GRANT USAGE ON SCHEMA gold, ops, audit TO if_app;
GRANT SELECT ON ALL TABLES IN SCHEMA ops TO if_app;
GRANT UPDATE (status, ack_by, ack_reason, ack_at) ON ops.reconciliation TO if_app;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA audit TO if_app;

-- Read-only validation: gold only.
GRANT USAGE ON SCHEMA gold TO if_readonly;

-- Tables dbt creates later in gold are readable by the app and the read-only role.
GRANT SELECT ON ALL TABLES IN SCHEMA gold TO if_app, if_readonly;
ALTER DEFAULT PRIVILEGES IN SCHEMA gold GRANT SELECT ON TABLES TO if_app, if_readonly;
