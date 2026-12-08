"""Ask a question: plan -> check -> run through the metric compiler -> narrate -> guard -> log.

The answer's number always comes from `run_metric`, exactly as on the Metrics page, with the
same receipt, SQL and "run it yourself". The model's two jobs are to fill in the request form
and to write one or two sentences about a result that already exists.
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass, field

import psycopg
from psycopg.types.json import Jsonb

from insightflow.ai import narrate as nar
from insightflow.ai.planner import (
    Complete,
    NotAnswerable,
    Plan,
    PlanError,
    PlannedRequest,
    load_dimension_values,
    plan_question,
    to_request,
)
from insightflow.metrics import registry
from insightflow.metrics.compiler import RequestError
from insightflow.metrics.service import MetricResult, data_context, run_metric


@dataclass
class Answer:
    question: str
    status: str                      # answered | not_answerable | invalid_plan | guard_failed | error
    message: str = ""                # shown when there is no result (why not)
    plan: Plan | None = None
    request: PlannedRequest | None = None
    result: MetricResult | None = None
    narrative: str = ""
    narrative_source: str = ""       # model | fallback
    rejected_numbers: list[str] = field(default_factory=list)
    model_calls: int = 0
    tokens: int = 0
    duration_ms: int = 0


def ask(conn: psycopg.Connection, question: str, complete: Complete, model: str, user: str,
        dim_values: dict[str, list[str]] | None = None) -> Answer:
    t0 = time.perf_counter()
    a = Answer(question.strip(), "error")
    cat, _, _ = registry.load()
    try:
        reporting_month = data_context(conn)["reporting_month"]
        conn.commit()
        dim_values = dim_values if dim_values is not None else load_dimension_values(conn, cat)
        conn.commit()
        a.plan, c = plan_question(question, cat, dim_values, reporting_month, complete)
        a.model_calls, a.tokens = 1, c.tokens or 0
        a.request = to_request(a.plan, cat, dim_values, reporting_month)
        a.result = run_metric(conn, a.request.metric_id, a.request.period, a.request.breakdown, a.request.filters,
                              a.request.comparison, user=user, log=True)
        f = nar.facts(a.result, cat.get(a.request.metric_id).name)
        a.status = "answered"
        try:
            text, c2 = nar.narrate(a.question, f, complete)
            a.model_calls += 1
            a.tokens += c2.tokens or 0
            a.rejected_numbers = nar.unknown_numbers(text, json.dumps(f, ensure_ascii=False))
            if text and not a.rejected_numbers:
                a.narrative, a.narrative_source = text, "model"
            else:
                a.status = "guard_failed" if a.rejected_numbers else a.status
        except Exception as e:  # noqa: BLE001 - the number is already computed; a failed sentence must not hide it
            print(f"narrative failed: {e}", file=sys.stderr)
        if not a.narrative:
            a.narrative, a.narrative_source = nar.fallback(f), "fallback"
    except NotAnswerable as e:
        a.status, a.message = "not_answerable", str(e)
    except (PlanError, RequestError) as e:
        a.status, a.message = "invalid_plan", str(e)
    except Exception as e:  # noqa: BLE001 - shown to the user as a plain error and logged
        a.status = "error"
        if type(e).__name__ == "RateLimitError":
            a.message = ("The free AI allowance is busy (Groq's per-minute limit). Wait a minute and ask again, "
                         "or use the Metrics page, which has no limit.")
        elif type(e).__name__ == "AuthenticationError":
            a.message = "Groq rejected the GROQ_API_KEY secret. Check it was copied whole (it starts with gsk_)."
        else:
            a.message = f"Something went wrong asking the model: {type(e).__name__}: {e}"
        if conn.info.transaction_status != psycopg.pq.TransactionStatus.IDLE:
            conn.rollback()
    a.duration_ms = int((time.perf_counter() - t0) * 1000)
    log(conn, a, model, user)
    return a


def log(conn: psycopg.Connection, a: Answer, model: str, user: str) -> None:
    detail = a.message or (f"numbers not in the result: {', '.join(a.rejected_numbers)}" if a.rejected_numbers
                           else None)
    try:
        conn.execute(
            """INSERT INTO audit.ai_log (user_email, question, model, plan, status, detail, narrative,
                   narrative_source, model_calls, tokens, duration_ms)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (user, a.question[:1000], model, Jsonb(a.plan.model_dump()) if a.plan else None, a.status, detail,
             a.narrative or None, a.narrative_source or None, a.model_calls, a.tokens or None, a.duration_ms))
        conn.commit()
    except psycopg.Error as e:  # e.g. migration 009 not applied yet: the answer still shows
        conn.rollback()
        print(f"ai_log not written: {e}", file=sys.stderr)


def asked_today(conn: psycopg.Connection) -> int:
    """Questions asked in the last 24 hours, for the daily cap (0 if the log table isn't there yet)."""
    try:
        n = conn.execute("SELECT count(*) FROM audit.ai_log WHERE at > now() - interval '1 day'").fetchone()[0]
        conn.commit()
        return int(n)
    except psycopg.Error:
        conn.rollback()
        return 0
