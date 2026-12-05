"""Load source-report files into bronze, exactly as received, with full lineage.

For each file:
  1. fingerprint it (sha256 of the bytes). The same content already loaded -> skipped.
  2. run the pre-load gate (gate.py). Blocked -> the batch is recorded with its findings, no rows load.
  3. COPY every data row into bronze.<source> as text, with _batch_id, _source_file,
     _source_row_number, _row_hash (md5 of the raw values) and _extra (unknown columns).
  4. profile each column into ops.column_profiles (layer = bronze).
Each file is its own transaction, so one bad file never loses the others.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import psycopg
from psycopg import sql

from insightflow.config import current_user
from insightflow.db import PIPELINE_LOCK_KEY, connect
from insightflow.ingest.gate import GateResult, check
from insightflow.ingest.source_specs import BY_FILE
from insightflow.profiling.profiler import profile_table

LINEAGE = ["_batch_id", "_source_file", "_source_row_number", "_row_hash", "_extra"]


@dataclass
class LoadResult:
    file_name: str
    status: str                       # loaded | blocked | skipped
    batch_id: uuid.UUID | None
    source: str | None
    rows: int
    rows_loaded: int
    gate: GateResult | None = None
    message: str = ""


@dataclass
class RunResult:
    run_id: uuid.UUID
    status: str
    files: list[LoadResult] = field(default_factory=list)


def read_csv(data: bytes) -> tuple[list[str], list[list[str]]]:
    text = data.decode("utf-8-sig")
    rows = list(csv.reader(io.StringIO(text)))
    rows = [r for r in rows if any(c.strip() for c in r)] if rows else []
    if not rows:
        return [], []
    return [h.strip() for h in rows[0]], rows[1:]


def row_hash(values: list[str]) -> str:
    return hashlib.md5("\x1f".join(values).encode("utf-8")).hexdigest()


def start_run(conn: psycopg.Connection, trigger: str, notes: str | None = None) -> uuid.UUID:
    run_id = uuid.uuid4()
    conn.execute("INSERT INTO ops.pipeline_runs (run_id, trigger, started_by, notes) VALUES (%s, %s, %s, %s)",
                 (run_id, trigger, current_user(), notes))
    conn.commit()
    return run_id


def finish_run(conn: psycopg.Connection, run_id: uuid.UUID, status: str) -> None:
    conn.execute("UPDATE ops.pipeline_runs SET status = %s, finished_at = now() WHERE run_id = %s", (status, run_id))
    conn.commit()


def load_file(conn: psycopg.Connection, run_id: uuid.UUID, path: Path) -> LoadResult:
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    name = path.name
    header, body = read_csv(data)

    already = conn.execute(
        "SELECT batch_id FROM ops.load_batches WHERE file_sha256 = %s AND status = 'loaded'", (sha,)).fetchone()
    if already:
        return LoadResult(name, "skipped", already[0], BY_FILE[name].source if name in BY_FILE else None,
                          len(body), 0, message="Identical file already loaded; skipped.")

    gate = check(name, header, body)
    batch_id = uuid.uuid4()
    blocked = gate.status == "block"
    with conn.transaction():
        conn.execute(
            """INSERT INTO ops.load_batches (batch_id, run_id, source, file_name, file_sha256, file_bytes, row_count,
                   rows_loaded, period_min, period_max, gate_status, gate_findings, status)
               VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s, %s, %s, %s, %s)""",
            (batch_id, run_id, gate.source, name, sha, len(data), len(body), gate.period_min, gate.period_max,
             gate.status, json.dumps([f.__dict__ for f in gate.findings]), "blocked" if blocked else "loaded"))
        if blocked:
            return LoadResult(name, "blocked", batch_id, gate.source, len(body), 0, gate,
                              "; ".join(f.message for f in gate.findings if f.severity == "block"))

        spec = BY_FILE[name]
        idx = {h: i for i, h in enumerate(header)}
        extras = [h for h in header if h not in spec.required]
        cols = spec.required + LINEAGE
        copy_sql = sql.SQL("COPY {} ({}) FROM STDIN").format(
            sql.Identifier("bronze", spec.source), sql.SQL(", ").join(map(sql.Identifier, cols)))
        with conn.cursor() as cur, cur.copy(copy_sql) as cp:
            for n, raw in enumerate(body, start=1):
                vals = list(raw) + [""] * (len(header) - len(raw))
                extra = {h: vals[idx[h]] for h in extras}
                if len(raw) > len(header):
                    extra.update({f"_col{len(header) + i + 1}": v for i, v in enumerate(raw[len(header):])})
                cp.write_row([vals[idx[c]] for c in spec.required]
                             + [batch_id, name, n, row_hash(list(raw)), json.dumps(extra) if extra else None])
        conn.execute("UPDATE ops.load_batches SET rows_loaded = %s WHERE batch_id = %s", (len(body), batch_id))
        _write_profiles(conn, run_id, batch_id, spec.source, header, body)
    return LoadResult(name, "loaded", batch_id, spec.source, len(body), len(body), gate)


def _write_profiles(conn, run_id, batch_id, table, header, body) -> None:
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO ops.column_profiles (run_id, batch_id, layer, table_name, column_name, position,
                   inferred_type, row_count, null_count, null_pct, distinct_count, min_value, max_value,
                   top_values, pattern_counts)
               VALUES (%s, %s, 'bronze', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            [(run_id, batch_id, table, p.column, p.position, p.inferred_type, p.rows, p.null_count, p.null_pct,
              p.distinct_count, p.min_value, p.max_value, json.dumps(p.top_values), json.dumps(p.pattern_counts))
             for p in profile_table(header, body)])


def csv_files(directory: Path) -> list[Path]:
    files = sorted(Path(directory).glob("*.csv"))
    if not files:
        raise FileNotFoundError(f"No .csv files in {directory}")
    return files


def load_files(conn: psycopg.Connection, run_id: uuid.UUID, files: list[Path]) -> list[LoadResult]:
    """Load files within an existing run (the caller holds the pipeline lock)."""
    out = []
    for path in files:
        out.append(load_file(conn, run_id, path))
        conn.commit()
    return out


@contextmanager
def pipeline_lock(conn: psycopg.Connection):
    """Only one pipeline run at a time (Postgres advisory lock)."""
    if not conn.execute("SELECT pg_try_advisory_lock(%s)", (PIPELINE_LOCK_KEY,)).fetchone()[0]:
        conn.rollback()
        raise RuntimeError("Another pipeline run is in progress. Try again when it finishes.")
    conn.commit()
    try:
        yield
    finally:
        conn.rollback()
        conn.execute("SELECT pg_advisory_unlock(%s)", (PIPELINE_LOCK_KEY,))
        conn.commit()


def load_directory(directory: Path, trigger: str = "cli", url: str | None = None) -> RunResult:
    """Load every .csv in `directory` into bronze as one run (no dbt). See pipeline/run.py for the full pipeline."""
    files = csv_files(directory)
    with connect(url) as conn, pipeline_lock(conn):
        run_id = start_run(conn, trigger, notes=f"load {directory}")
        result = RunResult(run_id, "running")
        try:
            result.files = load_files(conn, run_id, files)
            result.status = "succeeded"
        except Exception:
            conn.rollback()
            finish_run(conn, run_id, "failed")
            raise
        finish_run(conn, run_id, result.status)
        return result
