"""Record dbt test results as data-quality results, and compute the quality score.

Every dbt test becomes a row in ops.dq_checks (what the check is) and, per run, a row in
ops.dq_results (pass / warn / fail / error, number of failing rows).

Quality score = weighted share of checks that passed:
    error-severity checks weigh 3, warn-severity checks weigh 1.
It is always reported next to the plain count ("57 of 58 checks passed") so a single
number never hides which check failed.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

import psycopg

WEIGHTS = {"error": 3, "warn": 1}
STATUS = {"pass": "pass", "warn": "warn", "fail": "fail", "error": "error", "skipped": "skipped"}


@dataclass
class DQSummary:
    checks: int
    passed: int
    warned: int
    failed: int          # error-severity failures plus errors
    score: float | None

    def line(self) -> str:
        s = f"{self.score:.1%}" if self.score is not None else "n/a"
        return (f"Quality score {s}: {self.passed} of {self.checks} checks passed"
                f" ({self.warned} warning, {self.failed} failed)")


def _layer(node: dict, manifest: dict) -> str:
    """Layer of the model a test is attached to (silver / gold), from its dependencies."""
    deps = node.get("depends_on", {}).get("nodes", [])
    schemas = {manifest["nodes"][d].get("schema") for d in deps if d in manifest["nodes"]}
    schemas |= {"bronze" for d in deps if d.startswith("source.")}
    for layer in ("gold", "silver", "bronze"):
        if layer in schemas:
            return layer
    return "silver"


def check_rows(run_results: dict, manifest: dict) -> list[dict]:
    rows = []
    for r in run_results.get("results", []):
        uid = r["unique_id"]
        if not uid.startswith("test."):
            continue
        node = manifest["nodes"].get(uid, {})
        meta = node.get("test_metadata") or {}
        severity = str(node.get("config", {}).get("severity", "error")).lower()
        kind = meta.get("name") or node.get("name", "singular")
        rows.append({
            "check_id": uid,
            "layer": _layer(node, manifest),
            "kind": kind,
            "severity": "warn" if severity == "warn" else "error",
            "model": (node.get("attached_node") or "").split(".")[-1] or None,
            "column_name": node.get("column_name"),
            "description": node.get("description") or node.get("name"),
            "status": STATUS.get(r["status"], "error"),
            "failures": int(r.get("failures") or 0),
            "message": (r.get("message") or "")[:1000] or None,
        })
    return rows


def summarise(rows: list[dict]) -> DQSummary:
    passed = sum(1 for r in rows if r["status"] == "pass")
    warned = sum(1 for r in rows if r["status"] == "warn")
    failed = sum(1 for r in rows if r["status"] in ("fail", "error"))
    total_w = sum(WEIGHTS[r["severity"]] for r in rows if r["status"] != "skipped")
    pass_w = sum(WEIGHTS[r["severity"]] for r in rows if r["status"] == "pass")
    return DQSummary(len(rows), passed, warned, failed, (pass_w / total_w) if total_w else None)


def record(conn: psycopg.Connection, run_id: uuid.UUID, run_results: dict, manifest: dict) -> DQSummary:
    rows = check_rows(run_results, manifest)
    with conn.cursor() as cur:
        cur.executemany(
            """INSERT INTO ops.dq_checks (check_id, layer, kind, severity, model, column_name, description)
               VALUES (%(check_id)s, %(layer)s, %(kind)s, %(severity)s, %(model)s, %(column_name)s, %(description)s)
               ON CONFLICT (check_id) DO UPDATE SET layer = excluded.layer, kind = excluded.kind,
                   severity = excluded.severity, model = excluded.model, column_name = excluded.column_name,
                   description = excluded.description""", rows)
        cur.executemany(
            """INSERT INTO ops.dq_results (run_id, check_id, status, failures, message)
               VALUES (%(run_id)s, %(check_id)s, %(status)s, %(failures)s, %(message)s)""",
            [{**r, "run_id": run_id} for r in rows])
    summary = summarise(rows)
    conn.execute("UPDATE ops.pipeline_runs SET quality_score = %s, dbt_invocation_id = %s WHERE run_id = %s",
                 (summary.score, run_results.get("metadata", {}).get("invocation_id"), run_id))
    return summary
