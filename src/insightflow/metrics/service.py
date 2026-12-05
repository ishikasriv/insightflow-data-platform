"""Run a metric request: compile -> execute read-only -> receipt -> audit log.

Every result carries a receipt: what the metric means, its formula, the gold tables and the
source files behind them, the resolved period, filters, comparison, rows used, the exact
parameterised SQL, a "runnable" copy with the values inlined (paste it into psql and you get
the same number), the catalogue version, and the pipeline run and quality score of the data.
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

import psycopg
from psycopg import ClientCursor
from psycopg.types.json import Jsonb

from insightflow.config import current_user
from insightflow.metrics import registry
from insightflow.metrics.compiler import CompiledQuery, MetricRequest, compile_request
from insightflow.metrics.format import format_change, format_value, is_good
from insightflow.metrics.periods import Period, resolve

READ_ONLY_TIMEOUT_MS = 8000


@dataclass
class ResultRow:
    keys: dict[str, str]
    value: float | None
    display: str
    comparison_value: float | None = None
    comparison_display: str | None = None
    change: str | None = None
    change_is_flat: bool = True
    good: bool | None = None
    rows_used: int = 0


@dataclass
class MetricResult:
    request: MetricRequest
    total: ResultRow
    rows: list[ResultRow]
    receipt: dict
    queries: list[dict] = field(default_factory=list)


def data_context(conn: psycopg.Connection) -> dict:
    """Reporting month (latest month of actuals) and the pipeline run the gold data came from."""
    month = conn.execute("SELECT to_char(max(month_start), 'YYYY-MM') FROM gold.fct_sales_line").fetchone()[0]
    run = conn.execute("""SELECT run_id, quality_score, to_char(finished_at, 'YYYY-MM-DD HH24:MI')
                          FROM ops.pipeline_runs WHERE status = 'succeeded' AND quality_score IS NOT NULL
                          ORDER BY started_at DESC LIMIT 1""").fetchone()
    return {"reporting_month": month, "run_id": run[0] if run else None,
            "quality_score": float(run[1]) if run else None, "data_as_of": run[2] if run else None}


def _f(v) -> float | None:
    return float(v) if isinstance(v, Decimal | int | float) else None


def _execute(conn: psycopg.Connection, cq: CompiledQuery) -> tuple[list[tuple], list[str], dict]:
    """Run read-only with a timeout; return rows, column names and the query record."""
    sql_text = cq.query.as_string(conn)
    runnable = ClientCursor(conn).mogrify(cq.query, cq.params)
    t0 = time.perf_counter()
    if conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
        conn.commit()  # metric queries are reads; start a fresh read-only transaction
    with conn.transaction():
        conn.execute("SET TRANSACTION READ ONLY")
        conn.execute(f"SET LOCAL statement_timeout = {READ_ONLY_TIMEOUT_MS}")
        cur = conn.execute(cq.query, cq.params)
        cols = [d.name for d in cur.description]
        rows = cur.fetchall()
    ms = int((time.perf_counter() - t0) * 1000)
    return rows, cols, {"sql": sql_text, "params": cq.params, "runnable_sql": runnable, "duration_ms": ms}


def _to_row(r: dict, keys: list[str], fmt: str, direction: str, has_cmp: bool) -> ResultRow:
    row = ResultRow(keys={k[2:]: (str(r[k]) if r[k] is not None else "(none)") for k in keys},
                    value=_f(r["value"]), display=format_value(r["value"], fmt), rows_used=int(r["rows_used"] or 0))
    if has_cmp:
        row.comparison_value = _f(r["comparison_value"])
        row.comparison_display = format_value(r["comparison_value"], fmt)
        row.change, row.change_is_flat = format_change(r["variance"], r["variance_pct"], fmt)
        row.good = None if row.change_is_flat else is_good(r["variance"], direction)
    return row


def run_metric(conn: psycopg.Connection, metric_id: str, period: str | Period, breakdown: list[str] | None = None,
               filters: dict[str, list[str]] | None = None, comparison: str = "none",
               user: str | None = None, log: bool = True) -> MetricResult:
    cat, text, sha = registry.load()
    ctx = data_context(conn)
    per = period if isinstance(period, Period) else resolve(period, ctx["reporting_month"])
    req = MetricRequest(metric_id, per, list(breakdown or []), dict(filters or {}), comparison)  # type: ignore[arg-type]
    m = cat.get(req.metric_id)

    total_q = compile_request(cat, MetricRequest(req.metric_id, per, [], req.filters, req.comparison))
    t_rows, t_cols, t_rec = _execute(conn, total_q)
    total = _to_row(dict(zip(t_cols, t_rows[0], strict=True)), [], m.format, m.direction,
                    total_q.comparison_metric is not None)
    queries = [{"purpose": "total", **t_rec}]
    rows: list[ResultRow] = []
    if req.breakdown:
        bq = compile_request(cat, req)
        b_rows, b_cols, b_rec = _execute(conn, bq)
        rows = [_to_row(dict(zip(b_cols, r, strict=True)), bq.key_columns, m.format, m.direction,
                        bq.comparison_metric is not None) for r in b_rows]
        queries.append({"purpose": "breakdown by " + ", ".join(req.breakdown), **b_rec})

    version = registry.publish(conn, text, sha, user or current_user())
    conn.commit()
    bases = cat.base_aggregates(m.id)
    cmp_label = None
    if total_q.comparison_metric:
        cmp_label = (f"Budget: {cat.get(total_q.comparison_metric).name}, {per.label}" if req.comparison == "target"
                     else f"{'Same period last year' if req.comparison == 'prior_year' else 'Previous period'}: "
                          f"{total_q.comparison_period.label}")
    receipt = {
        "metric_id": m.id, "metric": m.name, "definition": m.description,
        "formula": cat.formula_text(m.id),
        "components": {a.id: cat.formula_text(a.id) for a in bases} if len(bases) > 1 else {},
        "gold_tables": sorted({f"gold.{a.fact}" for a in bases}),
        "source_files": sorted({cat.facts[a.fact].source_file for a in bases}),
        "period": {"label": per.label, "start": f"{per.start}-01", "end_month": per.end},
        "filters": req.filters or None,
        "breakdown": req.breakdown or None,
        "comparison": cmp_label,
        "rows_used": total.rows_used,
        "queries": queries,
        "catalogue_version": version,
        "data": ctx,
        "computed_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "note": "Ratios are ratio of totals. A zero base shows n/a.",
    }
    result = MetricResult(req, total, rows, receipt, queries)
    if log:
        _log(conn, result, version, ctx, user)
    return result


def _log(conn, result: MetricResult, version: int, ctx: dict, user: str | None) -> None:
    req = result.request
    for q in result.queries:
        conn.execute(
            """INSERT INTO audit.query_log (query_id, user_email, metric_id, request, sql_text, params, runnable_sql,
                   value, rows_used, duration_ms, catalogue_version, run_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (uuid.uuid4(), user or current_user(), req.metric_id,
             Jsonb({"period": [req.period.start, req.period.end], "breakdown": req.breakdown,
                    "filters": req.filters, "comparison": req.comparison, "purpose": q["purpose"]}),
             q["sql"], Jsonb(q["params"]), q["runnable_sql"], result.total.value, result.total.rows_used,
             q["duration_ms"], version, ctx["run_id"]))
    conn.commit()
