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
    sub.add_parser("status", help="Show bronze row counts and recent loads").set_defaults(fn=_status)
    a = ap.parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    main()
