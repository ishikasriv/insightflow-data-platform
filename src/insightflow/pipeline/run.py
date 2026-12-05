"""The full pipeline, as one recorded run:

  1. register the run (ops.pipeline_runs)
  2. gate + load new files into bronze, with lineage and bronze profiles   (ingest/bronze_loader.py)
  3. dbt build: seeds, silver, gold, and every data-quality test             (dbt/insightflow)
  4. record test results in ops.dq_checks / ops.dq_results + quality score   (dq_results.py)
  5. copy reconciliation into ops.reconciliation (acknowledgements carry)    (reconcile.py)
  6. profile silver tables into ops.column_profiles
  7. finish the run: succeeded, or failed if an error-severity check failed or dbt errored

Runs under a Postgres advisory lock, so two pipelines never write at the same time.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import psycopg

from insightflow.db import connect
from insightflow.ingest.bronze_loader import LoadResult, csv_files, finish_run, load_files, pipeline_lock, start_run
from insightflow.pipeline import dq_results, reconcile
from insightflow.pipeline.dbt_runner import manifest, run_dbt
from insightflow.profiling.profiler import profile_table

SILVER_TABLES = ["slv_revenue_lines", "slv_margin_lines", "slv_operations_monthly", "slv_expense_postings",
                 "slv_budget_lines"]


@dataclass
class PipelineResult:
    run_id: uuid.UUID
    status: str
    files: list[LoadResult] = field(default_factory=list)
    dq: dq_results.DQSummary | None = None
    recon: dict[str, int] = field(default_factory=dict)
    error: str | None = None


def profile_silver(conn: psycopg.Connection, run_id: uuid.UUID) -> None:
    for table in SILVER_TABLES:
        with conn.cursor() as cur:
            cur.execute(f"SELECT * FROM silver.{table}")  # table names are a fixed list above
            cols = [d.name for d in cur.description if not d.name.startswith("_")]
            idx = [i for i, d in enumerate(cur.description) if not d.name.startswith("_")]
            rows = [[None if r[i] is None else str(r[i]) for i in idx] for r in cur.fetchall()]
        profiles = profile_table(cols, rows)
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO ops.column_profiles (run_id, layer, table_name, column_name, position, inferred_type,
                       row_count, null_count, null_pct, distinct_count, min_value, max_value, top_values, pattern_counts)
                   VALUES (%s, 'silver', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                [(run_id, table, p.column, p.position, p.inferred_type, p.rows, p.null_count, p.null_pct,
                  p.distinct_count, p.min_value, p.max_value, json.dumps(p.top_values), json.dumps(p.pattern_counts))
                 for p in profiles])


def run_pipeline(directory: Path | None = None, trigger: str = "cli", url: str | None = None) -> PipelineResult:
    """Load `directory` (if given) and rebuild silver/gold with all checks, as one run."""
    files = csv_files(directory) if directory else []
    with connect(url) as conn, pipeline_lock(conn):
        run_id = start_run(conn, trigger, notes=f"pipeline {directory}" if directory else "pipeline (rebuild)")
        result = PipelineResult(run_id, "running")
        try:
            result.files = load_files(conn, run_id, files)
            ok, run_results = run_dbt(["build", "--store-failures", "--quiet"], url)
            if run_results is None:
                raise RuntimeError("dbt did not produce run results; see dbt/insightflow/logs/dbt.log")
            result.dq = dq_results.record(conn, run_id, run_results, manifest())
            dbt_errors = [r["unique_id"] for r in run_results["results"]
                          if not r["unique_id"].startswith("test.") and r["status"] == "error"]
            if dbt_errors:
                raise RuntimeError("dbt model(s) failed: " + ", ".join(dbt_errors))
            result.recon = reconcile.record(conn, run_id)
            profile_silver(conn, run_id)
            conn.commit()
            result.status = "succeeded" if ok and result.dq.failed == 0 else "failed"
            if result.status == "failed":
                result.error = "An error-severity data-quality check failed; see ops.dq_results."
        except Exception as e:  # record the failure, then re-raise
            conn.rollback()
            result.status, result.error = "failed", str(e)
            finish_run(conn, run_id, "failed")
            raise
        finish_run(conn, run_id, result.status)
        return result
