"""Command line: `insightflow <command>` (or `uv run insightflow <command>`)."""
from __future__ import annotations

import argparse
from pathlib import Path

from insightflow.config import ROOT, database_url


def _db_init(_a) -> None:
    from insightflow.db import ensure_database, migrate
    created = ensure_database()
    applied = migrate()
    print(f"Database {database_url().rsplit('/', 1)[-1]}: {'created' if created else 'exists'}")
    print("Applied migrations: " + (", ".join(applied) if applied else "none (up to date)"))


def _generate(a) -> None:
    from insightflow.generator.source_reports import OWNERS, write_files
    written = write_files(Path(a.out), a.through, a.month)
    for name, n in written.items():
        print(f"  {name:<24} {n:>6} rows   {OWNERS[name]}")


def _load(a) -> None:
    from insightflow.ingest.bronze_loader import load_directory
    res = load_directory(Path(a.dir), trigger=a.trigger)
    print(f"Run {res.run_id}: {res.status}")
    for f in res.files:
        print(f"  {f.file_name:<24} {f.status:<8} {f.rows_loaded:>6}/{f.rows:<6} rows"
              + (f"  gate={f.gate.status}" if f.gate else "") + (f"  {f.message}" if f.message else ""))
        if f.gate and f.status != "skipped":
            for x in f.gate.findings:
                print(f"      {x.severity:<5} {x.code:<22} {x.message}")


def _pipeline(a) -> None:
    from insightflow.pipeline.run import run_pipeline
    res = run_pipeline(Path(a.dir) if a.dir else None, trigger=a.trigger)
    print(f"Run {res.run_id}: {res.status}" + (f"  ({res.error})" if res.error else ""))
    for f in res.files:
        print(f"  load {f.file_name:<24} {f.status:<8} {f.rows_loaded:>6}/{f.rows:<6} rows"
              + (f"  gate={f.gate.status}" if f.gate else ""))
    if res.dq:
        print("  " + res.dq.line())
    if res.recon:
        print("  Reconciliation: " + ", ".join(f"{k} {v}" for k, v in sorted(res.recon.items())))
    print("  Details: insightflow dq-report")


def _dq_report(_a) -> None:
    from insightflow.db import connect
    with connect() as conn:
        run = conn.execute("""SELECT run_id, status, quality_score, to_char(started_at, 'YYYY-MM-DD HH24:MI')
                              FROM ops.pipeline_runs WHERE quality_score IS NOT NULL
                              ORDER BY started_at DESC LIMIT 1""").fetchone()
        if not run:
            print("No pipeline run with data-quality results yet. Run: insightflow pipeline")
            return
        run_id, status, score, at = run
        print(f"Latest pipeline run {at}  ({status})  quality score {float(score):.1%}")
        print("\nChecks by layer:")
        for layer, n, p, w, f in conn.execute("""
                SELECT c.layer, count(*), count(*) FILTER (WHERE r.status = 'pass'),
                       count(*) FILTER (WHERE r.status = 'warn'),
                       count(*) FILTER (WHERE r.status IN ('fail', 'error'))
                FROM ops.dq_results r JOIN ops.dq_checks c USING (check_id)
                WHERE r.run_id = %s GROUP BY c.layer ORDER BY c.layer""", (run_id,)).fetchall():
            print(f"  {layer:<7} {p:>3} of {n:<3} passed   {w} warning   {f} failed")
        issues = conn.execute("""
                SELECT r.status, c.severity, c.check_id, r.failures FROM ops.dq_results r
                JOIN ops.dq_checks c USING (check_id)
                WHERE r.run_id = %s AND r.status <> 'pass' ORDER BY c.severity, c.check_id""", (run_id,)).fetchall()
        print("\nChecks not passing:" if issues else "\nAll checks passed.")
        for st, sev, cid, failures in issues:
            print(f"  {st:<5} ({sev}) {cid.split('.')[-1]}: {failures} row(s)")
        print("\nRows set aside in silver:")
        for src, reason, n in conn.execute("""
                SELECT source, reason_code, count(*) FROM silver.slv_quarantine GROUP BY 1, 2
                UNION ALL SELECT source, removal_reason, count(*) FROM silver.slv_removed_rows GROUP BY 1, 2
                ORDER BY 1, 2""").fetchall():
            print(f"  {src:<20} {reason:<22} {n}")
        print("\nOpen reconciliation differences:")
        open_rows = conn.execute("""SELECT measure, month, region, value_a, value_b, diff, status
                                    FROM ops.reconciliation WHERE run_id = %s AND status <> 'ok'
                                    ORDER BY month, region""", (run_id,)).fetchall()
        for m, mon, reg, a, b, d, st in open_rows:
            print(f"  {m} {mon} {reg}: revenue report £{a:,.2f} vs margin report £{b:,.2f}"
                  f" (difference £{d:,.2f}) [{st}]")
        if not open_rows:
            print("  none")


def _metric(a) -> None:
    from insightflow.db import connect
    from insightflow.metrics.service import run_metric
    filters: dict[str, list[str]] = {}
    for f in a.filter or []:
        k, _, v = f.partition("=")
        filters.setdefault(k.strip(), []).extend(x.strip() for x in v.split(",") if x.strip())
    with connect() as conn:
        r = run_metric(conn, a.metric_id, a.period, a.by or [], filters, a.compare)
    rc = r.receipt
    print(f"\n{rc['metric']}  ·  {rc['period']['label']}" + (f"  ·  vs {rc['comparison']}" if rc["comparison"] else ""))
    t = r.total
    print(f"  {t.display}" + (f"   ({t.change} vs {t.comparison_display})" if t.change else ""))
    if r.rows:
        width = max(len(" / ".join(x.keys.values())) for x in r.rows) + 2
        for x in r.rows[: a.limit]:
            label = " / ".join(x.keys.values())
            extra = f"   vs {x.comparison_display:>16}   {x.change}" if x.change else ""
            print(f"  {label:<{width}}{x.display:>18}{extra}")
    print("\nReceipt")
    print(f"  Definition : {rc['definition']}")
    print(f"  Formula    : {rc['formula']}")
    for cid, ftxt in rc["components"].items():
        print(f"               {cid} = {ftxt}")
    print(f"  Period     : {rc['period']['label']} ({rc['period']['start']} to end of {rc['period']['end_month']})")
    print(f"  Filters    : {rc['filters'] or 'none'}")
    print(f"  Sources    : {', '.join(rc['gold_tables'])}  <-  {', '.join(rc['source_files'])}")
    print(f"  Rows used  : {rc['rows_used']:,}")
    d = rc["data"]
    print(f"  Data       : pipeline run {str(d['run_id'])[:8]} ({d['data_as_of']}), quality score "
          f"{d['quality_score']:.1%}, catalogue v{rc['catalogue_version']}" if d["run_id"] else "  Data       : n/a")
    q = rc["queries"][-1 if a.by else 0]
    print(f"\nSQL you can run yourself ({q['purpose']}, {q['duration_ms']} ms):\n")
    print(q["runnable_sql"] + ";")


def _ai_eval(a) -> None:
    import os

    from insightflow.ai.evaluate import run
    from insightflow.ai.groq_client import DEFAULT_MODEL, groq_complete
    from insightflow.db import connect
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        raise SystemExit("Set GROQ_API_KEY (in .env) first: a free key from console.groq.com.")
    model = a.model or os.environ.get("GROQ_MODEL", DEFAULT_MODEL)
    with connect() as conn:
        s = run(conn, groq_complete(key, model, max_retries=6), model, pause_s=a.pause)
    print(f"\nPlan accuracy ({model}, reporting month {s['reporting_month']}): {s['passed']} of {s['cases']} "
          f"({s['accuracy']:.0%}). Answerable {s['answerable']['passed']}/{s['answerable']['cases']}, "
          f"refused correctly {s['should_refuse']['passed']}/{s['should_refuse']['cases']}. "
          f"Held-out cases {s['holdout']['passed']}/{s['holdout']['cases']}. "
          "Details: evaluation/results/ai_eval.json")


def _benchmark(a) -> None:
    from insightflow.benchmark import run_benchmark
    from insightflow.db import connect
    with connect() as conn:
        res = run_benchmark(conn, [Path(d) for d in (a.data or [str(ROOT / "data" / "sources")])])
    for c in res.cases:
        mark = {"pass": "PASS", "fail": "FAIL", "skipped": "skip"}[c.status]
        print(f"  {mark}  {c.id}  {c.metric:<22} {c.period:<18} {c.keys_checked:>3} values"
              + (f"  {c.detail}" if c.detail else ""))
        for mm in c.mismatches[:3]:
            print(f"          {mm['what']} {mm['key']}: platform {mm['platform']} vs truth {mm['truth']}")
    print("\n" + res.line())
    if res.failed:
        raise SystemExit(1)


def _lineage(_a) -> None:
    from insightflow.pipeline.lineage import write_lineage_doc
    print(f"Wrote {write_lineage_doc()}")


def _status(_a) -> None:
    from insightflow.db import connect
    with connect() as conn:
        print("Bronze row counts:")
        for (t,) in conn.execute("""SELECT table_name FROM information_schema.tables
                                     WHERE table_schema = 'bronze' ORDER BY 1""").fetchall():
            n = conn.execute(f'SELECT count(*) FROM bronze."{t}"').fetchone()[0]  # names from catalog
            print(f"  bronze.{t:<22} {n:>7}")
        print("Latest load batches:")
        for row in conn.execute("""SELECT file_name, status, gate_status, rows_loaded, period_min, period_max,
                                          to_char(loaded_at, 'YYYY-MM-DD HH24:MI')
                                     FROM ops.load_batches ORDER BY loaded_at DESC LIMIT 12""").fetchall():
            print("  {:<24} {:<8} gate={:<5} {:>6} rows  {}..{}  {}".format(*row))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="insightflow", description="InsightFlow Data Platform")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("db-init", help="Create the database and apply migrations").set_defaults(fn=_db_init)
    g = sub.add_parser("generate", help="Write synthetic source reports")
    g.add_argument("--out", default=str(ROOT / "data" / "sources"))
    x = g.add_mutually_exclusive_group()
    x.add_argument("--through")
    x.add_argument("--month")
    g.set_defaults(fn=_generate)
    ld = sub.add_parser("load", help="Load a folder of source reports into bronze")
    ld.add_argument("--dir", default=str(ROOT / "data" / "sources"))
    ld.add_argument("--trigger", default="cli", choices=["cli", "ci", "upload", "test"])
    ld.set_defaults(fn=_load)
    pl = sub.add_parser("pipeline", help="Load a folder (optional) and rebuild silver/gold with all DQ checks")
    pl.add_argument("--dir", help="Folder of source reports to load first (default: rebuild only)")
    pl.add_argument("--trigger", default="cli", choices=["cli", "ci", "upload", "test"])
    pl.set_defaults(fn=_pipeline)
    sub.add_parser("dq-report", help="Data-quality report for the latest pipeline run").set_defaults(fn=_dq_report)
    mt = sub.add_parser("metric", help="Calculate a metric with its receipt and the SQL behind it")
    mt.add_argument("metric_id", help="e.g. NET_REVENUE, GROSS_MARGIN_PCT (see metrics/catalogue.yml)")
    mt.add_argument("--period", default="latest", help="2026-08 | 2026-07..2026-09 | 'Q1 FY27' | FY26 | fytd | latest")
    mt.add_argument("--by", action="append", help="breakdown dimension (repeatable): region, product, month, ...")
    mt.add_argument("--filter", action="append", help="dimension=value[,value] (repeatable)")
    mt.add_argument("--compare", default="none", choices=["none", "prior_period", "prior_year", "target"])
    mt.add_argument("--limit", type=int, default=25)
    mt.set_defaults(fn=_metric)
    bm = sub.add_parser("benchmark", help="Check every metric case against the independent ground truth")
    bm.add_argument("--data", action="append", default=None,
                    help="folder(s) of raw files that were loaded (default: data/sources)")
    bm.set_defaults(fn=_benchmark)
    ae = sub.add_parser("ai-eval", help="Plan accuracy of the AI questions (needs GROQ_API_KEY)")
    ae.add_argument("--model", default=None, help="Groq model id (default: GROQ_MODEL or openai/gpt-oss-120b)")
    ae.add_argument("--pause", type=float, default=8.0, help="seconds between questions (free-tier token limit)")
    ae.set_defaults(fn=_ai_eval)
    sub.add_parser("lineage", help="Write docs/lineage.md (Mermaid) from the dbt manifest").set_defaults(fn=_lineage)
    sub.add_parser("status", help="Show bronze row counts and recent loads").set_defaults(fn=_status)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
