"""Copy gold reconciliation into ops.reconciliation for this run.

An acknowledgement (who, why) carries forward to the next run only if the difference is
unchanged. If the numbers move, the difference reopens and must be looked at again.
"""
from __future__ import annotations

import uuid

import psycopg


def record(conn: psycopg.Connection, run_id: uuid.UUID) -> dict[str, int]:
    conn.execute(
        """
        INSERT INTO ops.reconciliation (run_id, measure, month, region, source_a, source_b, value_a, value_b,
                                        diff, diff_pct, status, ack_by, ack_reason, ack_at)
        SELECT %(run_id)s, g.measure, g.month, g.region, g.source_a, g.source_b, g.value_a, g.value_b,
               g.diff, g.diff_pct,
               CASE WHEN g.status = 'open' AND prev.status = 'acknowledged' AND prev.diff = g.diff
                    THEN 'acknowledged' ELSE g.status END,
               CASE WHEN g.status = 'open' AND prev.diff = g.diff THEN prev.ack_by END,
               CASE WHEN g.status = 'open' AND prev.diff = g.diff THEN prev.ack_reason END,
               CASE WHEN g.status = 'open' AND prev.diff = g.diff THEN prev.ack_at END
        FROM gold.recon_net_sales_monthly g
        LEFT JOIN LATERAL (
            SELECT r.status, r.diff, r.ack_by, r.ack_reason, r.ack_at
            FROM ops.reconciliation r
            JOIN ops.pipeline_runs p ON p.run_id = r.run_id
            WHERE r.measure = g.measure AND r.month = g.month AND r.region = g.region AND r.run_id <> %(run_id)s
            ORDER BY p.started_at DESC
            LIMIT 1) prev ON true
        """, {"run_id": run_id})
    rows = conn.execute("SELECT status, count(*) FROM ops.reconciliation WHERE run_id = %s GROUP BY status",
                        (run_id,)).fetchall()
    return dict(rows)


def acknowledge(conn: psycopg.Connection, run_id: uuid.UUID, measure: str, month: str, region: str,
                by: str, reason: str) -> None:
    """Mark an open difference as reviewed. A reason of at least 10 characters is required."""
    if len((reason or "").strip()) < 10:
        raise ValueError("Give a reason of at least 10 characters.")
    n = conn.execute(
        """UPDATE ops.reconciliation SET status = 'acknowledged', ack_by = %s, ack_reason = %s, ack_at = now()
           WHERE run_id = %s AND measure = %s AND month = %s AND region = %s AND status = 'open'""",
        (by, reason.strip(), run_id, measure, month, region)).rowcount
    if n != 1:
        raise LookupError("No open difference found for that run, measure, month and region.")
