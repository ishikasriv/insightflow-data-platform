-- M7: every AI question, what the model planned, and what happened to it.
--
-- The model never writes SQL. It only fills in a metric request (metric, period, breakdown,
-- filters, comparison); the request is validated and run by the same compiler as the Metrics page,
-- whose SQL is logged in audit.query_log as usual. This table records the question and the plan,
-- so plan accuracy and refusals can be reviewed, and caps the number of model calls per day.

CREATE TABLE IF NOT EXISTS audit.ai_log (
    ask_id          bigserial PRIMARY KEY,
    at              timestamptz NOT NULL DEFAULT now(),
    user_email      text NOT NULL,
    question        text NOT NULL,
    model           text NOT NULL,
    plan            jsonb,                 -- what the model returned (schema-constrained)
    status          text NOT NULL,         -- answered | not_answerable | invalid_plan | guard_failed | error
    detail          text,                  -- why a plan was refused, or the error
    narrative       text,                  -- the sentence shown (model-written, or the fallback)
    narrative_source text,                 -- model | fallback
    model_calls     int NOT NULL DEFAULT 0,
    tokens          int,
    duration_ms     int
);
CREATE INDEX IF NOT EXISTS ai_log_at ON audit.ai_log (at DESC);

-- Append-only for the app, like the rest of the audit trail.
GRANT SELECT, INSERT ON audit.ai_log TO if_app;
GRANT USAGE ON SEQUENCE audit.ai_log_ask_id_seq TO if_app;
REVOKE UPDATE, DELETE ON audit.ai_log FROM if_app;
