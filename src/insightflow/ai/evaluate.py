"""Plan accuracy: run every question in evaluation/ai_questions.yaml through the planner and the
same checks the app applies, and compare the request with the expected one. No metric SQL runs.

Writes evaluation/results/ai_eval.json (each case, what the model planned, pass/fail and why).
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import psycopg
import yaml

from insightflow.ai.planner import (
    Complete,
    PlanError,
    clip_to_actuals,
    load_dimension_values,
    plan_question,
    to_request,
)
from insightflow.config import ROOT
from insightflow.metrics import registry
from insightflow.metrics.periods import resolve
from insightflow.metrics.service import data_context

CASES = ROOT / "evaluation" / "ai_questions.yaml"
RESULTS = ROOT / "evaluation" / "results" / "ai_eval.json"


@dataclass
class CaseResult:
    id: str
    question: str
    passed: bool
    why: str
    plan: dict | None
    tokens: int | None


def _check(case: dict, req, cat, reporting_month: str) -> str:
    """'' when the request matches the case, else what differs."""
    diffs = []
    allowed = case.get("metric_any") or [case["metric"]]
    if req.metric_id not in allowed:
        diffs.append(f"metric {req.metric_id}, expected {' or '.join(allowed)}")
    # the app cuts actuals at the reporting month, so the expected period is cut the same way
    want, _ = clip_to_actuals(resolve(str(case.get("period", "latest")), reporting_month), req.metric_id, cat,
                              reporting_month)
    if (req.period.start, req.period.end) != (want.start, want.end):
        diffs.append(f"period {req.period.start}..{req.period.end}, expected {want.start}..{want.end}")
    if req.comparison != case.get("compare", "none"):
        diffs.append(f"comparison {req.comparison}, expected {case.get('compare', 'none')}")
    if sorted(req.breakdown) != sorted(case.get("by", [])):
        diffs.append(f"breakdown {req.breakdown}, expected {case.get('by', [])}")
    got_f = {k: sorted(v) for k, v in req.filters.items()}
    want_f = {k: sorted(v) for k, v in (case.get("filter") or {}).items()}
    if got_f != want_f:
        diffs.append(f"filters {got_f}, expected {want_f}")
    return "; ".join(diffs)


def run(conn: psycopg.Connection, complete: Complete, model: str, cases_path: Path = CASES,
        out: Path = RESULTS, pause_s: float = 0.0) -> dict:
    cat, _, _ = registry.load()
    rm = data_context(conn)["reporting_month"]
    dims = load_dimension_values(conn, cat)
    cases = yaml.safe_load(cases_path.read_text(encoding="utf-8"))["cases"]
    results: list[CaseResult] = []
    for case in cases:
        plan, tokens = None, None
        try:
            p, c = plan_question(case["q"], cat, dims, rm, complete)
            plan, tokens = p.model_dump(), c.tokens
            req = to_request(p, cat, dims, rm)
            if case.get("refuse"):
                passed, why = False, f"ran {req.metric_id} ({req.period.label}) instead of refusing"
            else:
                why = _check(case, req, cat, rm)
                passed = not why
        except PlanError as e:
            passed = bool(case.get("refuse"))
            why = "" if passed else f"refused: {e}"
        results.append(CaseResult(case["id"], case["q"], passed, why, plan, tokens))
        print(f"{'PASS' if passed else 'FAIL'} {case['id']} {case['q']}" + (f"\n     {why}" if why else ""),
              flush=True)
        if pause_s:
            time.sleep(pause_s)
    n_pass = sum(r.passed for r in results)
    summary = {
        "model": model, "reporting_month": rm, "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "cases": len(results), "passed": n_pass, "accuracy": round(n_pass / len(results), 4) if results else None,
        "answerable": {"cases": sum(not c.get("refuse") for c in cases),
                       "passed": sum(r.passed for r, c in zip(results, cases, strict=True) if not c.get("refuse"))},
        "should_refuse": {"cases": sum(bool(c.get("refuse")) for c in cases),
                          "passed": sum(r.passed for r, c in zip(results, cases, strict=True) if c.get("refuse"))},
        "tuning_set": {"cases": sum(not c.get("holdout") for c in cases),
                       "passed": sum(r.passed for r, c in zip(results, cases, strict=True) if not c.get("holdout"))},
        "holdout": {"cases": sum(bool(c.get("holdout")) for c in cases),
                    "passed": sum(r.passed for r, c in zip(results, cases, strict=True) if c.get("holdout"))},
        "results": [asdict(r) for r in results],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary
