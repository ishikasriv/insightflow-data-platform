"""The AI planner can only produce requests the compiler accepts, and the number guard only lets
through numbers that are in the result. No model is called: plans are written by hand."""
import json

import pytest

from insightflow.ai import narrate as nar
from insightflow.ai.planner import (
    MAX_QUESTION_CHARS,
    Completion,
    NotAnswerable,
    Plan,
    PlanError,
    plan_question,
    plan_schema,
    system_prompt,
    to_request,
)
from insightflow.metrics import registry

CAT, _, _ = registry.load()
DIMS = {"region": ["APAC", "EMEA", "LATAM", "North America"], "channel": ["Direct", "Distributor", "Online"],
        "category": ["Bearings", "Electrical", "Fasteners", "Hydraulics", "Tools"], "warehouse": ["EMEA-WH1"],
        "budget_line": ["COGS", "Opex", "Revenue"], "customer": [f"C{i}" for i in range(1001, 1181)]}
RM = "2026-08"


def plan(**kw) -> Plan:
    base = {"answerable": True, "reason_if_not": "", "metric_id": "NET_REVENUE", "period": "latest",
            "comparison": "none", "breakdown": [], "filters": [], "assumptions": ""}
    return Plan.model_validate({**base, **kw})


def _walk(schema):
    yield schema
    for sub in schema.get("properties", {}).values():
        yield from _walk(sub)
    if "items" in schema:
        yield from _walk(schema["items"])


def test_schema_is_strict_everywhere():
    for node in _walk(plan_schema(CAT)):
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert set(node["required"]) == set(node["properties"])


def test_schema_limits_metrics_to_the_catalogue():
    ids = plan_schema(CAT)["properties"]["metric_id"]["enum"]
    assert set(ids) == {m.id for m in CAT.metrics} | {""}


def test_prompt_lists_metrics_values_and_reporting_month():
    p = system_prompt(CAT, DIMS, RM)
    assert "NET_REVENUE" in p and "ON_TIME_RATE" in p and "EMEA" in p and "2026-08" in p
    assert "C1001" in p and "C1180" not in p      # long lists are described, not listed


def test_a_good_plan_becomes_a_request_with_canonical_values():
    r = to_request(plan(metric_id="NET_REVENUE", period="Q4 FY26", comparison="target", breakdown=["region"],
                        filters=[{"dimension": "region", "values": ["emea", " north america "]}]), CAT, DIMS, RM)
    assert (r.period.start, r.period.end) == ("2026-04", "2026-06")
    assert r.filters == {"region": ["EMEA", "North America"]} and r.breakdown == ["region"]


@pytest.mark.parametrize(("kw", "message"), [
    ({"filters": [{"dimension": "region", "values": ["Mars"]}]}, "isn't a known region"),
    ({"period": "next tuesday"}, "Unrecognised period"),
    ({"comparison": "target", "breakdown": ["channel"]}, "budget isn't split by channel"),
    ({"breakdown": ["region", "channel", "category"]}, "At most 2"),
    ({"metric_id": "PROFIT_PER_EMPLOYEE"}, "isn't a metric"),
    ({"metric_id": "ON_TIME_RATE", "breakdown": ["channel"]}, "can't be broken down by 'channel'"),
])
def test_bad_plans_are_refused_with_a_reason(kw, message):
    with pytest.raises(PlanError, match=message):
        to_request(plan(**kw), CAT, DIMS, RM)


def test_actuals_past_the_reporting_month_are_cut_and_the_cut_is_said():
    r = to_request(plan(period="FY27", comparison="prior_year"), CAT, DIMS, RM)
    assert (r.period.start, r.period.end) == ("2026-07", "2026-08")
    assert "Actuals run to Aug 2026" in r.assumptions


def test_budget_metrics_keep_future_months():
    r = to_request(plan(metric_id="BUDGET_REVENUE", period="FY27"), CAT, DIMS, RM)
    assert (r.period.start, r.period.end) == ("2026-07", "2027-06") and r.assumptions == ""


def test_a_period_wholly_after_the_actuals_is_refused():
    with pytest.raises(PlanError, match="no actuals after Aug 2026"):
        to_request(plan(period="2026-11"), CAT, DIMS, RM)


def test_not_answerable_carries_the_models_reason():
    with pytest.raises(NotAnswerable, match="forecast"):
        to_request(plan(answerable=False, metric_id="", reason_if_not="It asks for a forecast."), CAT, DIMS, RM)


def test_plan_question_sends_the_schema_and_parses_the_reply():
    seen = {}

    def fake(system, user, schema):
        seen.update(system=system, user=user, schema=schema)
        return Completion(plan(metric_id="UNITS_SOLD").model_dump_json(), 321)

    p, c = plan_question("  units sold last month? ", CAT, DIMS, RM, fake)
    assert p.metric_id == "UNITS_SOLD" and c.tokens == 321
    assert seen["user"] == "units sold last month?" and seen["schema"] == plan_schema(CAT)


@pytest.mark.parametrize("reply", ["not json", '{"answerable": true}', json.dumps({**plan().model_dump(), "sql": "x"})])
def test_malformed_replies_are_refused(reply):
    with pytest.raises(PlanError, match="wasn't a valid request"):
        plan_question("q", CAT, DIMS, RM, lambda *_: Completion(reply))


def test_empty_and_long_questions_are_refused_before_calling_the_model():
    def boom(*_):
        raise AssertionError("model called")
    for q in ("   ", "x" * (MAX_QUESTION_CHARS + 1)):
        with pytest.raises(PlanError):
            plan_question(q, CAT, DIMS, RM, boom)


# ---- number guard ---------------------------------------------------------------------------------
FACTS = {"metric": "Net revenue", "period": "Q1 FY27 (Jul–Sep 2026)", "value": "£707,951.16",
         "compared_with": "Budget: Budget revenue, Q1 FY27", "comparison_value": "£690,000.00", "change": "+£17,951.16 (+2.6%)",
         "rows_highest_first": [{"region": "EMEA", "value": "£250,123.45"}, {"region": "APAC", "value": "£98,000.10"}]}
FT = json.dumps(FACTS, ensure_ascii=False)


def test_guard_accepts_numbers_copied_or_rounded():
    ok = ("Net revenue for Q1 FY27 was £707,951.16, up £17,951.16 (+2.6%) on £690,000.00; "
          "EMEA led at £250,123 and APAC was £98,000.1.")
    assert nar.unknown_numbers(ok, FT) == []


@pytest.mark.parametrize("bad", ["Net revenue was £710,000.", "EMEA was 35% of the total.",
                                 "EMEA and APAC together made £348,123.55.", "Revenue grew 3% in 2025."])
def test_guard_rejects_numbers_that_are_not_in_the_result(bad):
    assert nar.unknown_numbers(bad, FT)


def test_fallback_uses_only_fact_numbers():
    text = nar.fallback(FACTS)
    assert nar.unknown_numbers(text, FT) == []
    assert "EMEA" in text and "APAC" in text and "£707,951.16" in text
