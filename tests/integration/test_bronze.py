"""Bronze end to end on a throwaway database (insightflow_test): migrations, gate, lineage,
idempotent re-loads, blocked files and the new-month drop. Skipped if Postgres isn't reachable.
"""
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
from psycopg import sql

from insightflow.config import MIGRATIONS, database_url
from insightflow.db import migrate
from insightflow.generator.source_reports import write_files
from insightflow.ingest.bronze_loader import load_directory
from insightflow.ingest.source_specs import SPECS

TEST_DB = "insightflow_test"


def _url(db: str) -> str:
    return urlunparse(urlparse(database_url())._replace(path=f"/{db}"))


@pytest.fixture(scope="module")
def db_url():
    try:
        admin = psycopg.connect(_url("postgres"), autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("Postgres isn't running")
    with admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(TEST_DB)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB)))
    url = _url(TEST_DB)
    assert len(migrate(url)) == len(list(MIGRATIONS.glob("*.sql")))
    yield url


@pytest.fixture(scope="module")
def files():
    with tempfile.TemporaryDirectory() as tmp:
        back, drop = Path(tmp) / "sources", Path(tmp) / "drop"
        counts = write_files(back, through="2026-08")
        write_files(drop, month="2026-09")
        yield back, drop, counts


def _q(url, query, *params):
    with psycopg.connect(url) as c:
        return c.execute(query, params).fetchall()


def test_migrations_are_idempotent(db_url):
    assert migrate(db_url) == []


def test_bronze_columns_match_source_specs(db_url):
    for spec in SPECS.values():
        cols = [r[0] for r in _q(db_url, """SELECT column_name FROM information_schema.columns
            WHERE table_schema='bronze' AND table_name=%s AND column_name NOT LIKE '\\_%%' ORDER BY ordinal_position""",
                                 spec.source)]
        assert cols == spec.required, spec.source


def test_backfill_loads_with_lineage(db_url, files):
    back, _, counts = files
    res = load_directory(back, trigger="test", url=db_url)
    assert res.status == "succeeded"
    by_file = {f.file_name: f for f in res.files}
    for name, n in counts.items():
        assert by_file[name].status == "loaded" and by_file[name].rows_loaded == n
    assert by_file["revenue_invoices.csv"].gate.status == "warn"
    for spec in SPECS.values():
        (n,) = _q(db_url, f'SELECT count(*) FROM bronze."{spec.source}"')[0]
        assert n == counts[spec.file_name]
    # lineage: row numbers are 1..n per file, and raw text is untouched
    (lo, hi) = _q(db_url, "SELECT min(_source_row_number), max(_source_row_number) FROM bronze.revenue_invoices")[0]
    assert (lo, hi) == (1, counts["revenue_invoices.csv"])
    (dmy,) = _q(db_url, r"SELECT count(*) FROM bronze.revenue_invoices WHERE invoice_date ~ '^\d{2}/\d{2}/\d{4}$'")[0]
    (gbp,) = _q(db_url, "SELECT count(*) FROM bronze.revenue_invoices WHERE gross_sales LIKE '£%%'")[0]
    (dups,) = _q(db_url, """SELECT coalesce(sum(c - 1), 0) FROM (SELECT count(*) c FROM bronze.revenue_invoices
                             GROUP BY _row_hash HAVING count(*) > 1) d""")[0]
    assert (dmy, gbp, dups) == (359, 233, 23)
    # one bronze profile row per column per loaded file
    (profiles,) = _q(db_url, "SELECT count(*) FROM ops.column_profiles WHERE run_id = %s AND layer = 'bronze'",
                     res.run_id)[0]
    assert profiles == sum(len(s.required) for s in SPECS.values())


def test_reload_is_skipped(db_url, files):
    back, _, _ = files
    res = load_directory(back, trigger="test", url=db_url)
    assert {f.status for f in res.files} == {"skipped"}
    (batches,) = _q(db_url, "SELECT count(*) FROM ops.load_batches WHERE status = 'loaded'")[0]
    assert batches == 5


def test_new_month_drop_is_a_new_batch(db_url, files):
    _, drop, _ = files
    res = load_directory(drop, trigger="test", url=db_url)
    assert {f.status for f in res.files} == {"loaded"}
    (n,) = _q(db_url, "SELECT count(*) FROM bronze.revenue_invoices")[0]
    assert n == 12100
    (periods,) = _q(db_url, """SELECT array_agg(DISTINCT period_max) FROM ops.load_batches
                               WHERE run_id = %s""", res.run_id)[0]
    assert periods == ["2026-09"]


def test_blocked_file_is_recorded_not_loaded(db_url):
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "budget_fy.csv"
        p.write_text("region,Jul 2026,Aug 2026,Sep 2026\nEMEA,1,2,3\n", encoding="utf-8")
        res = load_directory(Path(tmp), trigger="test", url=db_url)
    f = res.files[0]
    assert f.status == "blocked" and f.rows_loaded == 0
    assert re.search(r"summarised report", f.message)
    (status, findings) = _q(db_url, "SELECT status, gate_findings FROM ops.load_batches WHERE batch_id = %s",
                            f.batch_id)[0]
    assert status == "blocked" and any(x["code"] == "SUMMARISED_REPORT" for x in findings)
    (n,) = _q(db_url, "SELECT count(*) FROM bronze.budget_fy WHERE _batch_id = %s", f.batch_id)[0]
    assert n == 0


def test_pipeline_runs_recorded(db_url):
    rows = _q(db_url, "SELECT status, count(*) FROM ops.pipeline_runs GROUP BY status")
    assert dict(rows) == {"succeeded": 4}
