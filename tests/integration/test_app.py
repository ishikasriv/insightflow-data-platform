"""Streamlit app, headless (streamlit.testing AppTest) against a throwaway database with the
backfill loaded: every page renders without errors, the Metrics page shows the right number,
"Run it yourself" matches, the sandbox refuses non-gold access, and sign-off enforces a reason.
"""
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
from psycopg import sql
from streamlit.testing.v1 import AppTest

from insightflow.config import ROOT, database_url
from insightflow.db import migrate
from insightflow.generator.source_reports import write_files
from insightflow.pipeline.run import run_pipeline

TEST_DB = "insightflow_test_app"
APP = str(ROOT / "app" / "streamlit_app.py")
PAGES = ["views/home.py", "views/metrics.py", "views/reconciliation.py", "views/sql_sandbox.py", "views/layers.py",
         "views/data_quality.py", "views/profiling.py", "views/pipeline_runs.py", "views/upload.py", "views/ask.py"]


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
    with tempfile.TemporaryDirectory() as tmp:
        write_files(Path(tmp), through="2026-08")
        assert run_pipeline(Path(tmp), trigger="test", url=url).status == "succeeded"
    old = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    yield url
    if old is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = old


def _app(page: str | None = None) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=120)
    at.run()
    if page:
        at.switch_page(page)
        at.run()
    return at


@pytest.mark.parametrize("page", PAGES)
def test_every_page_renders(db_url, page):
    at = _app(page)
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.title) == 1


def test_home_shows_confidence_tiles(db_url):
    at = _app()
    # labels start with a Material icon, e.g. ":material/verified: Data-quality score"
    labels = {re.sub(r"^:material/\w+: ", "", m.label): m.value for m in at.metric}
    assert labels["Data-quality score"] == "99.4%"
    assert labels["Open reconciliation differences"] == "1"
    # regression: a DataFrame column named "at" once rendered as "<pandas...iLocIndexer object>"
    assert not any("object at 0x" in c.value for c in at.caption)


def test_metric_delta_arrow_follows_the_sign(db_url):
    """Regression: the typographic minus made Streamlit draw a green up-arrow for a −7.7% variance."""
    at = _app("views/metrics.py")
    at.selectbox[2].select("vs budget").run()
    kpi = at.metric[0]
    assert kpi.delta.startswith("-£58,948.84 (−7.7%)")   # ASCII minus first -> down arrow


def test_metrics_page_value_and_run_it_yourself(db_url):
    at = _app("views/metrics.py")
    kpi = at.metric[0]
    assert kpi.value == "£707,951.16"                     # net revenue, latest month (Aug 2026)
    assert "Aug 2026" in kpi.label
    assert any("SUM(" in c.value for c in at.code)         # the SQL is shown
    next(b for b in at.button if b.label.startswith("Run it yourself")).click().run()
    assert not at.exception
    assert any("matches the number above" in s.value for s in at.success)


def test_metrics_page_refuses_budget_by_product(db_url):
    at = _app("views/metrics.py")
    at.selectbox[2].select("vs budget").run()            # Compare
    at.multiselect[0].select("product").run()            # Break down by
    assert any("budget isn't split by product" in w.value for w in at.warning)


def test_sandbox_is_gold_only(db_url):
    at = _app("views/sql_sandbox.py")
    at.text_area[0].input("SELECT count(*) FROM bronze.revenue_invoices").run()
    next(b for b in at.button if b.label == "Run").click().run()
    assert any("only read the gold schema" in e.value for e in at.error)
    at.text_area[0].input("DELETE FROM gold.fct_sales_line").run()
    next(b for b in at.button if b.label == "Run").click().run()
    assert any("Only SELECT" in w.value for w in at.warning)


@pytest.fixture
def as_role(monkeypatch):
    def set_role(role: str):
        monkeypatch.setenv("INSIGHTFLOW_ROLE", role)
    return set_role


def test_reviewer_is_read_only(db_url, as_role):
    as_role("reviewer")
    at = _app("views/reconciliation.py")
    assert not at.exception
    labels = [b.label for b in at.button]
    assert "Approve month" not in labels and "Acknowledge" not in labels
    assert any("Read-only" in i.value for i in at.info)


def test_owner_sees_admin_page(db_url, as_role):
    as_role("owner")
    at = _app("views/admin.py")
    assert not at.exception
    assert at.title[0].value == "Users & activity"


def test_signoff_requires_reason_with_open_differences(db_url):
    at = _app("views/reconciliation.py")
    approve = next(b for b in at.button if b.label == "Approve month")
    approve.click().run()
    assert any("give a reason" in e.value for e in at.error)
    with psycopg.connect(db_url) as conn:
        assert conn.execute("SELECT count(*) FROM audit.approvals").fetchone()[0] == 0
