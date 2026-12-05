-- Metric benchmark results: platform (SQL on gold) vs independent ground truth (Python on raw files).
-- One row per benchmark run; `details` holds every case with expected and actual values.
CREATE TABLE IF NOT EXISTS ops.benchmark_runs (
    benchmark_id      uuid PRIMARY KEY,
    pipeline_run_id   uuid REFERENCES ops.pipeline_runs (run_id),
    catalogue_version integer,
    cases             integer NOT NULL,
    passed            integer NOT NULL,
    failed            integer NOT NULL,
    skipped           integer NOT NULL,
    accuracy          numeric(6, 5),          -- passed / (passed + failed); skipped excluded
    data_files        jsonb NOT NULL,         -- sha256 of every raw file the ground truth read
    details           jsonb NOT NULL,
    created_by        text NOT NULL,
    created_at        timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT ON ops.benchmark_runs TO if_app;
GRANT SELECT, INSERT ON ops.benchmark_runs TO if_pipeline;
