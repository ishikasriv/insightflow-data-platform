"""Full medallion pipeline on a throwaway database (insightflow_test_pipeline):
bronze -> dbt silver/gold -> data-quality results -> reconciliation -> silver profiles.
Skipped if Postgres isn't reachable. Takes ~1 minute (several dbt builds).
"""
import tempfile
import uuid
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
from psycopg import sql

from insightflow.config import database_url
from insightflow.db import migrate
from insightflow.generator.source_reports import write_files
from insightflow.pipeline import reconcile
from insightflow.pipeline.lineage import DOT_SNAPSHOT, dot
from insightflow.pipeline.run import run_pipeline

TEST_DB = "insightflow_test_pipeline"


def _url(db):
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
    migrate(url)
    yield url


@pytest.fixture(scope="module")
def dirs():
    with tempfile.TemporaryDirectory() as tmp:
        back, drop = Path(tmp) / "sources", Path(tmp) / "drop"
        write_files(back, through="2026-08")
        write_files(drop, month="2026-09")
        yield back, drop


def _q(url, query, *params):
    with psycopg.connect(url) as c:
        return c.execute(query, params).fetchall()


def _one(url, query, *params):
    return _q(url, query, *params)[0][0]


def test_backfill_pipeline(db_url, dirs):
    back, _ = dirs
    res = run_pipeline(back, trigger="test", url=db_url)
    assert res.status == "succeeded", res.error
    assert res.dq.failed == 0 and res.dq.warned == 1 and res.dq.passed == res.dq.checks - 1
    assert res.recon == {"ok": 103, "open": 1}
    # only the planted gap is open
    (month, region, diff) = _q(db_url, """SELECT month, region, diff FROM ops.reconciliation
                                          WHERE run_id = %s AND status = 'open'""", res.run_id)[0]
    assert (month, region) == ("2026-08", "APAC") and float(diff) == pytest.approx(49381.08, abs=0.01)
    # nothing lost between layers
    assert _one(db_url, "SELECT count(*) FROM silver.slv_revenue_lines") == 11636
    assert _one(db_url, "SELECT count(*) FROM silver.slv_removed_rows WHERE removal_reason = 'DUPLICATE'") == 23
    assert _one(db_url, "SELECT count(*) FROM gold.fct_sales_line") == 11636
    flags = dict(_q(db_url, "SELECT f, count(*) FROM silver.slv_revenue_lines, unnest(_dq_flags) f GROUP BY f"))
    assert flags == {"DATE_DMY_COERCED": 358, "CURRENCY_TEXT_COERCED": 232}
    # results and profiles recorded
    assert _one(db_url, "SELECT count(*) FROM ops.dq_results WHERE run_id = %s", res.run_id) == res.dq.checks
    assert _one(db_url, "SELECT quality_score FROM ops.pipeline_runs WHERE run_id = %s", res.run_id) > 0.9
    assert _one(db_url, """SELECT count(DISTINCT table_name) FROM ops.column_profiles
                           WHERE run_id = %s AND layer = 'silver'""", res.run_id) == 5


def test_lineage_snapshot_is_current(db_url):
    """The hosted app draws docs/lineage.dot. If this fails, run `make lineage` and commit the result."""
    assert DOT_SNAPSHOT.read_text(encoding="utf-8").strip() == dot().strip()


def test_fiscal_calendar(db_url):
    rows = dict(_q(db_url, """SELECT to_char(date, 'YYYY-MM'), fiscal_quarter_label FROM gold.dim_date
                              WHERE date IN ('2026-06-30', '2026-07-01', '2026-09-30', '2027-01-01')"""))
    assert rows == {"2026-06": "Q4 FY26", "2026-07": "Q1 FY27", "2026-09": "Q1 FY27", "2027-01": "Q3 FY27"}


def test_acknowledgement_carries_forward_when_unchanged(db_url):
    run_id = _one(db_url, "SELECT run_id FROM ops.pipeline_runs ORDER BY started_at DESC LIMIT 1")
    with psycopg.connect(db_url) as conn:
        with pytest.raises(ValueError):
            reconcile.acknowledge(conn, run_id, "net_sales", "2026-08", "APAC", "tester", "short")
        reconcile.acknowledge(conn, run_id, "net_sales", "2026-08", "APAC", "tester",
                              "APAC Aug invoices missing from margin report; reissue requested")
    res = run_pipeline(None, trigger="test", url=db_url)  # rebuild, no new files
    assert res.recon == {"ok": 103, "acknowledged": 1}


def test_new_month_drop(db_url, dirs):
    _, drop = dirs
    res = run_pipeline(drop, trigger="test", url=db_url)
    assert res.status == "succeeded", res.error
    assert {f.status for f in res.files} == {"loaded"}
    assert _one(db_url, "SELECT count(*) FROM silver.slv_revenue_lines") == 12076
    assert _one(db_url, "SELECT count(*) FROM silver.slv_removed_rows WHERE removal_reason = 'DUPLICATE'") == 24
    assert _one(db_url, "SELECT max(month_start) FROM gold.fct_sales_line").isoformat() == "2026-09-01"
    assert res.recon.get("acknowledged") == 1 and "open" not in res.recon   # gap unchanged, still acknowledged


def test_bad_rows_are_quarantined_not_lost(db_url):
    batch = uuid.uuid4()
    with psycopg.connect(db_url) as conn:
        run = conn.execute("SELECT run_id FROM ops.pipeline_runs ORDER BY started_at DESC LIMIT 1").fetchone()[0]
        conn.execute("""INSERT INTO ops.load_batches (batch_id, run_id, source, file_name, file_sha256, file_bytes,
                            row_count, rows_loaded, gate_status, status)
                        VALUES (%s, %s, 'revenue_invoices', 'manual_fix.csv', %s, 1, 3, 3, 'warn', 'loaded')""",
                     (batch, run, uuid.uuid4().hex * 2))
        bad = [("31/02/2026", "INV-1", "C1001", "EMEA", "Hex Bolt M8", "Fasteners", "Direct", "1", "1", "1", "0", "1"),
               ("2026-09-01", "INV-2", "C1001", "Atlantis", "Hex Bolt M8", "Fasteners", "Direct", "1", "1", "1", "0", "1"),
               ("2026-09-02", "INV-3", "C1001", "EMEA", "Hex Bolt M8", "Fasteners", "Direct", "1", "n/a", "1", "0", "1")]
        for i, r in enumerate(bad, start=1):
            conn.execute("""INSERT INTO bronze.revenue_invoices (invoice_date, invoice_no, customer_id, region, product,
                                category, channel, quantity, unit_price, gross_sales, discount, net_sales,
                                _batch_id, _source_file, _source_row_number, _row_hash)
                            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'manual_fix.csv',%s,%s)""",
                         (*r, batch, i, uuid.uuid4().hex))
    res = run_pipeline(None, trigger="test", url=db_url)
    assert res.status == "succeeded"            # quarantine is a warning, not a failure
    reasons = dict(_q(db_url, "SELECT _source_row_number, reason_code FROM silver.slv_quarantine"))
    assert reasons == {1: "DATE_UNPARSEABLE", 2: "UNKNOWN_REGION", 3: "NUMBER_UNPARSEABLE"}
    statuses = dict(_q(db_url, """SELECT c.check_id, r.status FROM ops.dq_results r JOIN ops.dq_checks c USING
                                  (check_id) WHERE r.run_id = %s""", res.run_id))
    assert statuses["test.insightflow.assert_no_quarantined_rows"] == "warn"
    assert statuses["test.insightflow.assert_row_count_balance"] == "pass"   # bronze = silver + quarantine + removed
