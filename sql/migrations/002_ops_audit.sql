-- Operational and audit tables. These are written by the pipeline and the app, never by dbt.

CREATE TABLE IF NOT EXISTS ops.pipeline_runs (
    run_id          uuid PRIMARY KEY,
    trigger         text NOT NULL CHECK (trigger IN ('cli', 'ci', 'upload', 'test')),
    started_by      text NOT NULL,
    git_sha         text,
    status          text NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'succeeded', 'failed')),
    started_at      timestamptz NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    dbt_invocation_id text,
    quality_score   numeric(5, 4),          -- 0..1, set when DQ results are recorded (M2)
    notes           text
);

CREATE TABLE IF NOT EXISTS ops.load_batches (
    batch_id        uuid PRIMARY KEY,
    run_id          uuid NOT NULL REFERENCES ops.pipeline_runs (run_id),
    source          text,                   -- bronze table; null if the file was unknown
    file_name       text NOT NULL,
    file_sha256     char(64) NOT NULL,
    file_bytes      bigint NOT NULL,
    row_count       integer NOT NULL,       -- data rows in the file
    rows_loaded     integer NOT NULL DEFAULT 0,
    period_min      text,                   -- YYYY-MM
    period_max      text,
    gate_status     text NOT NULL CHECK (gate_status IN ('pass', 'warn', 'block')),
    gate_findings   jsonb NOT NULL DEFAULT '[]',
    status          text NOT NULL CHECK (status IN ('loaded', 'blocked')),
    loaded_at       timestamptz NOT NULL DEFAULT now()
);
-- The same file content is only ever loaded once; a re-run skips it.
CREATE UNIQUE INDEX IF NOT EXISTS load_batches_loaded_file_uq
    ON ops.load_batches (file_sha256) WHERE status = 'loaded';

CREATE TABLE IF NOT EXISTS ops.column_profiles (
    profile_id      bigserial PRIMARY KEY,
    run_id          uuid NOT NULL REFERENCES ops.pipeline_runs (run_id),
    batch_id        uuid REFERENCES ops.load_batches (batch_id),
    layer           text NOT NULL CHECK (layer IN ('bronze', 'silver', 'gold')),
    table_name      text NOT NULL,
    column_name     text NOT NULL,
    position        integer NOT NULL,
    inferred_type   text NOT NULL,
    row_count       integer NOT NULL,
    null_count      integer NOT NULL,
    null_pct        numeric(6, 4) NOT NULL,
    distinct_count  integer NOT NULL,
    min_value       text,
    max_value       text,
    top_values      jsonb NOT NULL DEFAULT '[]',
    pattern_counts  jsonb NOT NULL DEFAULT '{}',
    profiled_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS column_profiles_lookup ON ops.column_profiles (layer, table_name, run_id);

CREATE TABLE IF NOT EXISTS ops.dq_checks (
    check_id        text PRIMARY KEY,       -- dbt unique_id, or a pipeline check name
    layer           text NOT NULL,
    kind            text NOT NULL,          -- not_null, unique, row_count_balance, reconciliation, ...
    severity        text NOT NULL CHECK (severity IN ('error', 'warn')),
    model           text,
    column_name     text,
    description     text
);

CREATE TABLE IF NOT EXISTS ops.dq_results (
    run_id          uuid NOT NULL REFERENCES ops.pipeline_runs (run_id),
    check_id        text NOT NULL REFERENCES ops.dq_checks (check_id),
    status          text NOT NULL CHECK (status IN ('pass', 'warn', 'fail', 'error', 'skipped')),
    failures        integer NOT NULL DEFAULT 0,
    message         text,
    executed_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, check_id)
);

CREATE TABLE IF NOT EXISTS ops.reconciliation (
    run_id          uuid NOT NULL REFERENCES ops.pipeline_runs (run_id),
    measure         text NOT NULL,
    month           text NOT NULL,          -- YYYY-MM
    region          text NOT NULL,
    source_a        text NOT NULL,
    source_b        text NOT NULL,
    value_a         numeric(18, 2),
    value_b         numeric(18, 2),
    diff            numeric(18, 2),
    diff_pct        numeric(9, 6),
    status          text NOT NULL CHECK (status IN ('ok', 'open', 'acknowledged')),
    ack_by          text,
    ack_reason      text,
    ack_at          timestamptz,
    PRIMARY KEY (run_id, measure, month, region)
);

CREATE TABLE IF NOT EXISTS ops.metric_catalogue_versions (
    version         integer PRIMARY KEY,
    sha256          char(64) NOT NULL,
    catalogue_yaml  text NOT NULL,
    published_by    text NOT NULL,
    published_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit.app_users (
    email           text PRIMARY KEY,
    role            text NOT NULL CHECK (role IN ('owner', 'preparer', 'reviewer')),
    added_by        text NOT NULL,
    added_at        timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit.query_log (
    query_id        uuid PRIMARY KEY,
    user_email      text,
    metric_id       text NOT NULL,
    request         jsonb NOT NULL,         -- metric, period, breakdown, filters, comparison
    sql_text        text NOT NULL,          -- parameterised SQL that ran
    params          jsonb NOT NULL,
    runnable_sql    text NOT NULL,          -- same SQL with literals inlined, for copy/paste validation
    value           numeric,
    rows_used       integer,
    duration_ms     integer,
    catalogue_version integer,
    run_id          uuid,
    created_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS audit.approvals (
    approval_id     uuid PRIMARY KEY,
    run_id          uuid NOT NULL REFERENCES ops.pipeline_runs (run_id),
    report_month    text NOT NULL,
    approver        text NOT NULL,
    decision        text NOT NULL CHECK (decision IN ('approved', 'reopened')),
    open_recon_count integer NOT NULL DEFAULT 0,
    ack_reason      text,                   -- required when open_recon_count > 0 (alpha DEC-024)
    decided_at      timestamptz NOT NULL DEFAULT now(),
    CHECK (decision <> 'approved' OR open_recon_count = 0 OR length(coalesce(ack_reason, '')) >= 10)
);
