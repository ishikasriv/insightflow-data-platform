"""Metric layer on a full pipeline (backfill + Sep 2026 drop) in a throwaway database:
benchmark vs independent ground truth, "run it yourself" as the read-only role, audit log,
idempotent re-runs, and a negative control proving the benchmark catches a 1p error.
"""
import tempfile
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
from psycopg import sql

from insightflow.benchmark import run_benchmark
from insightflow.config import database_url
from insightflow.db import migrate
from insightflow.generator.source_reports import write_files
from insightflow.metrics.compiler import RequestError
from insightflow.metrics.service import run_metric
from insightflow.pipeline.run import run_pipeline

TEST_DB = "insightflow_test_metrics"


def _url(db):
    return urlunparse(urlparse(database_url())._replace(path=f"/{db}"))


@pytest.fixture(scope="module")
def env():
    try:
        admin = psycopg.connect(_url("postgres"), autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("Postgres isn't running")
    with admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(TEST_DB)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB)))
    url = _url(TEST_DB)
    migrate(url)
    with tempfile.TemporaryDirectory() as tmp:
        back, drop = Path(tmp) / "sources", Path(tmp) / "drop"
        write_files(back, through="2026-08")
        write_files(drop, month="2026-09")
        assert run_pipeline(back, trigger="test", url=url).status == "succeeded"
        assert run_pipeline(drop, trigger="test", url=url).status == "succeeded"
        yield url, [back, drop]


def test_benchmark_all_cases_pass_including_sep(env):
    url, folders = env
    with psycopg.connect(url) as conn:
        res = run_benchmark(conn, folders)
        assert res.failed == 0, [c for c in res.cases if c.status == "fail"]
        assert res.skipped == 0 and res.passed == len(res.cases) >= 38
        assert conn.execute("SELECT accuracy FROM ops.benchmark_runs ORDER BY created_at DESC LIMIT 1").fetchone()[0] == 1


def test_benchmark_refuses_mismatched_data(env):
    url, folders = env
    with psycopg.connect(url) as conn, pytest.raises(RuntimeError, match="different files"):
        run_benchmark(conn, folders[:1], record=False)       # DB also has the Sep drop


def test_planted_scenarios_visible(env):
    url, _ = env
    with psycopg.connect(url) as conn:
        emea = run_metric(conn, "DISCOUNT_RATE", "Q1 FY27", [], {"region": ["EMEA"]}, "prior_year", log=False)
        assert emea.total.value - emea.total.comparison_value > 0.05          # EMEA discounting up ~6 pts
        na = run_metric(conn, "ON_TIME_RATE", "2026-09", [], {"region": ["North America"]}, "prior_year", log=False)
        assert na.total.comparison_value - na.total.value > 0.08               # NA on-time dip ~11 pts
        fr = run_metric(conn, "FREIGHT_EXPENSE", "2026-08..2026-09", [], {"region": ["APAC"]}, "prior_year", log=False)
        # Each APAC freight posting is x2.3 in Aug-Sep 2026, but the number of postings (2-4 a month) and their
        # sizes vary, so the total is ~1.8x the prior year (+76.5% on this seed), not 2.3x. The benchmark checks
        # the exact figure independently; here we only check the overrun is clearly visible.
        assert fr.total.value / fr.total.comparison_value > 1.5                # APAC freight overrun


def test_run_it_yourself_as_read_only_role(env):
    url, _ = env
    with psycopg.connect(url) as conn:
        r = run_metric(conn, "GROSS_MARGIN_PCT", "Q1 FY27", ["region"], {}, "prior_year")
        runnable = r.queries[-1]["runnable_sql"]
        with conn.transaction():
            conn.execute("SET LOCAL ROLE if_readonly")
            rows = conn.execute(runnable).fetchall()
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("SELECT count(*) FROM bronze.revenue_invoices")     # gold only
        by_region = {row[0]: float(row[1]) for row in rows}
        assert by_region == {x.keys["region"]: x.value for x in r.rows}
        logged = conn.execute("SELECT count(*) FROM audit.query_log WHERE metric_id = 'GROSS_MARGIN_PCT'").fetchone()[0]
        assert logged == 2                                                       # total + breakdown


def test_rejected_requests_explain_why(env):
    url, _ = env
    with psycopg.connect(url) as conn, pytest.raises(RequestError, match="budget isn't split by product"):
        run_metric(conn, "NET_REVENUE", "2026-08", ["product"], {}, "target", log=False)


def test_rerun_is_idempotent(env):
    url, _ = env
    with psycopg.connect(url) as conn:
        before = run_metric(conn, "NET_REVENUE", "FY26", ["region", "month"], {}, "target", log=False)
    res = run_pipeline(None, trigger="test", url=url)
    assert res.status == "succeeded"
    with psycopg.connect(url) as conn:
        after = run_metric(conn, "NET_REVENUE", "FY26", ["region", "month"], {}, "target", log=False)
        assert [(r.keys, r.value, r.comparison_value) for r in before.rows] == \
               [(r.keys, r.value, r.comparison_value) for r in after.rows]
        assert conn.execute("SELECT count(*) FROM ops.load_batches WHERE status = 'loaded'").fetchone()[0] == 9


def test_negative_control_benchmark_catches_a_penny(env):
    """Sabotage one invoice line in gold by 1p: the benchmark must fail; a rebuild restores it."""
    url, folders = env
    with psycopg.connect(url) as conn:
        conn.execute("""UPDATE gold.fct_sales_line SET net_sales = net_sales + 0.01
                        WHERE invoice_no = (SELECT min(invoice_no) FROM gold.fct_sales_line
                                            WHERE month_start = '2026-08-01')""")
        conn.commit()
        res = run_benchmark(conn, folders, record=False)
        assert res.failed >= 1
        assert any(c.id == "C01" and c.status == "fail" for c in res.cases)
    assert run_pipeline(None, trigger="test", url=url).status == "succeeded"   # gold rebuilt from silver
    with psycopg.connect(url) as conn:
        assert run_benchmark(conn, folders, record=False).failed == 0
