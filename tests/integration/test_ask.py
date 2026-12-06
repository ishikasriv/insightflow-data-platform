"""Ask end to end on a throwaway database, as the app's role (if_app), with a scripted model:
the answer equals run_metric's number, the plan and outcome are logged, a sentence with an
invented number is replaced, and an unanswerable question runs nothing."""
import json
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
from psycopg import sql

from insightflow.ai.ask import ask, asked_today
from insightflow.ai.planner import Completion
from insightflow.config import database_url
from insightflow.db import migrate
from insightflow.generator.source_reports import write_files
from insightflow.metrics.service import run_metric
from insightflow.pipeline.run import run_pipeline

TEST_DB = "insightflow_test_ask"


def _url(db):
    return urlunparse(urlparse(database_url())._replace(path=f"/{db}"))


@pytest.fixture(scope="module")
def url(tmp_path_factory):
    try:
        admin = psycopg.connect(_url("postgres"), autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("Postgres isn't running")
    with admin:
        admin.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(TEST_DB)))
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB)))
    u = _url(TEST_DB)
    migrate(u)
    src = tmp_path_factory.mktemp("sources")
    write_files(src, through="2026-08")
    assert run_pipeline(src, trigger="test", url=u).status == "succeeded"
    return u


def scripted(plan: dict, sentence: str):
    """A fake model: the first call (with a schema) returns the plan, the second the sentence."""
    calls = []

    def complete(system, user, schema):
        calls.append(schema is not None)
        return Completion(json.dumps(plan), 100) if schema is not None else Completion(sentence, 50)
    complete.calls = calls
    return complete


PLAN = {"answerable": True, "reason_if_not": "", "metric_id": "NET_REVENUE", "period": "latest",
        "comparison": "target", "breakdown": ["region"], "filters": [{"dimension": "region", "values": ["emea"]}],
        "assumptions": ""}


def as_app(url):
    conn = psycopg.connect(url)
    conn.execute("SET ROLE if_app")
    conn.commit()
    return conn


def last_log(url):
    with psycopg.connect(url) as conn:
        return conn.execute("""SELECT status, plan->>'metric_id', narrative_source, detail, model_calls, tokens,
                                      user_email FROM audit.ai_log ORDER BY ask_id DESC LIMIT 1""").fetchone()


def test_answer_matches_the_metric_layer_and_is_logged(url):
    with as_app(url) as conn:
        want = run_metric(conn, "NET_REVENUE", "latest", ["region"], {"region": ["EMEA"]}, "target", log=False)
        model = scripted(PLAN, f"Net revenue in EMEA was {want.total.display}.")
        a = ask(conn, "net revenue in europe vs budget by region", model, "test-model", "guest")
    assert a.status == "answered" and a.narrative_source == "model"
    assert a.result.total.value == want.total.value
    assert a.request.filters == {"region": ["EMEA"]}
    assert model.calls == [True, False]
    assert last_log(url) == ("answered", "NET_REVENUE", "model", None, 2, 150, "guest")


def test_a_sentence_with_an_invented_number_is_replaced(url):
    with as_app(url) as conn:
        a = ask(conn, "net revenue in EMEA?", scripted(PLAN, "Net revenue in EMEA was £1,000,000, up 12%."),
                "test-model", "guest")
    assert a.status == "guard_failed" and a.narrative_source == "fallback"
    assert set(a.rejected_numbers) == {"1000000", "12"}
    assert a.result.total.display in a.narrative
    status, _, source, detail, *_ = last_log(url)
    assert (status, source) == ("guard_failed", "fallback") and "1000000" in detail


def test_unanswerable_and_invalid_plans_run_no_sql(url):
    with psycopg.connect(url) as conn:
        before = conn.execute("SELECT count(*) FROM audit.query_log").fetchone()[0]
    with as_app(url) as conn:
        no = ask(conn, "why did sales fall?", scripted({**PLAN, "answerable": False, "metric_id": "",
                                                        "reason_if_not": "It asks for a cause."}, ""), "m", "guest")
        bad = ask(conn, "revenue on Mars", scripted({**PLAN, "filters": [{"dimension": "region", "values": ["Mars"]}]},
                                                    ""), "m", "guest")
        assert asked_today(conn) >= 4
    assert (no.status, no.result) == ("not_answerable", None) and "cause" in no.message
    assert (bad.status, bad.result) == ("invalid_plan", None) and "Mars" in bad.message
    with psycopg.connect(url) as conn:
        assert conn.execute("SELECT count(*) FROM audit.query_log").fetchone()[0] == before


def test_the_app_role_cannot_rewrite_the_ai_log(url):
    with as_app(url) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
        conn.execute("DELETE FROM audit.ai_log")


def test_a_rate_limited_model_gets_a_plain_message(url):
    class RateLimitError(Exception):
        pass

    def limited(*_):
        raise RateLimitError("429")
    with as_app(url) as conn:
        a = ask(conn, "net revenue?", limited, "m", "guest")
    assert a.status == "error" and "per-minute limit" in a.message and a.result is None
