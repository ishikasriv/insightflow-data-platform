-- M5: who did what in the app, and database-level limits on what the app can do.
--
-- audit.app_events: sign-ins, uploads, acknowledgements, approvals and role changes (append-only for the app).
-- The Streamlit app runs every query inside `SET LOCAL ROLE if_app`, so even a bug in a page can't
-- change data outside the few writes granted here. Pipeline runs (Upload) use the pipeline's own rights,
-- and the app only offers Upload to Preparers and Owners.

CREATE TABLE IF NOT EXISTS audit.app_events (
    event_id    bigserial PRIMARY KEY,
    at          timestamptz NOT NULL DEFAULT now(),
    user_email  text NOT NULL,
    role        text NOT NULL,
    event       text NOT NULL,            -- sign_in, upload, acknowledge, approve, role_change, user_removed
    detail      jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS app_events_at ON audit.app_events (at DESC);

-- The app can read every layer (to show it), but write only audit rows and acknowledgements.
GRANT USAGE ON SCHEMA bronze, silver, dq_failures TO if_app;
GRANT SELECT ON ALL TABLES IN SCHEMA bronze, silver, dq_failures TO if_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA silver GRANT SELECT ON TABLES TO if_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA dq_failures GRANT SELECT ON TABLES TO if_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA bronze GRANT SELECT ON TABLES TO if_app;
-- (information_schema is already readable by every role; an explicit grant there needs a superuser,
--  which the hosted Supabase login is not, so none is made. Amended in M6 before any hosted deploy.)

GRANT SELECT, INSERT ON audit.app_events TO if_app;
GRANT USAGE ON SEQUENCE audit.app_events_event_id_seq TO if_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON audit.app_users TO if_app;
-- metric receipts record the catalogue version the first time new catalogue content is used
GRANT INSERT ON ops.metric_catalogue_versions TO if_app;
-- the metric service logs each query
GRANT INSERT ON audit.query_log TO if_app;
-- audit trail is append-only for the app: no UPDATE or DELETE on app_events, query_log or approvals
REVOKE UPDATE, DELETE ON audit.app_events, audit.query_log, audit.approvals FROM if_app;
