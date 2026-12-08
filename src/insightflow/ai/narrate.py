"""A one- or two-sentence answer in plain English, and the number guard that checks it.

The model only sees the facts of a result that has already been computed (formatted values,
comparisons, breakdown rows) and is told to copy numbers exactly. The guard then checks every
number in its sentence against those facts: each must equal a fact's number, or that number
rounded to fewer decimal places. One unknown number and the sentence is thrown away; a plain
template built from the same facts is shown instead, and the rejection is logged.
"""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation

from insightflow.ai.planner import Complete, Completion
from insightflow.metrics.service import MetricResult

MAX_FACT_ROWS = 15
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def facts(r: MetricResult, metric_name: str) -> dict:
    """The only things the narrative may mention."""
    rc, t = r.receipt, r.total
    out = {"metric": metric_name, "period": rc["period"]["label"], "value": t.display}
    if rc["filters"]:
        out["filters"] = rc["filters"]
    if t.change:
        out["compared_with"] = rc["comparison"]
        out["comparison_value"] = t.comparison_display
        out["change"] = t.change
    if r.rows:
        rows = sorted(r.rows, key=lambda x: (x.value is None, -(x.value or 0)))
        out["breakdown_by"] = r.request.breakdown
        out["rows_highest_first"] = [
            {**x.keys, "value": x.display, **({"change": x.change} if x.change else {})}
            for x in rows[:MAX_FACT_ROWS]]
        if len(rows) > MAX_FACT_ROWS:
            out["rows_not_shown"] = len(rows) - MAX_FACT_ROWS
    return out


def _numbers(text: str) -> list[str]:
    return [n.replace(",", "") for n in _NUMBER.findall(text)]


def unknown_numbers(narrative: str, fact_text: str) -> list[str]:
    """Numbers in the narrative that don't come from the facts (exactly, or rounded)."""
    known: set[Decimal] = set()
    for n in _numbers(fact_text):
        try:
            d = Decimal(n)
        except InvalidOperation:
            continue
        known.add(d)
        for places in range(max(0, -d.as_tuple().exponent)):
            known.add(d.quantize(Decimal(1).scaleb(-places)))
    bad = []
    for n in _numbers(narrative):
        try:
            if Decimal(n) not in known:
                bad.append(n)
        except InvalidOperation:
            bad.append(n)
    return bad


NARRATIVE_SYSTEM = """You answer a finance question in one or two plain sentences, using only the facts given.
- Copy every number exactly as it is written in the facts, with its £ or % sign.
- Never calculate a new number: no totals, differences, shares, averages or rankings by amount that aren't
  in the facts.
- Don't guess at causes and don't add advice.
- If the facts include a comparison, say whether the value is above or below it.
Reply with the sentences only."""


def narrate(question: str, f: dict, complete: Complete) -> tuple[str, Completion]:
    c = complete(NARRATIVE_SYSTEM, f"Question: {question}\n\nFacts (JSON):\n{json.dumps(f, ensure_ascii=False)}",
                 None)
    return c.text.strip(), c


def fallback(f: dict) -> str:
    """A plain sentence from the same facts, used when the model's sentence fails the guard."""
    s = f"{f['metric']} for {f['period']} was {f['value']}"
    if "filters" in f:
        s += " (" + "; ".join(f"{k}: {', '.join(v)}" for k, v in f["filters"].items()) + ")"
    if "change" in f:
        s += f", {f['change']} against {f['comparison_value']} ({f['compared_with']})"
    s += "."
    rows = f.get("rows_highest_first") or []
    if len(rows) > 1:
        def name(row: dict) -> str:
            return ", ".join(str(v) for k, v in row.items() if k not in ("value", "change"))
        s += f" Highest: {name(rows[0])} at {rows[0]['value']}; lowest shown: {name(rows[-1])} at {rows[-1]['value']}."
    return s
