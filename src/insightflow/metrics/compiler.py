"""Compile a metric request into ONE parameterised SQL statement against the gold layer.

Safety by construction:
  * identifiers (tables, columns) come only from the validated catalogue and are emitted with
    psycopg.sql.Identifier, never by string formatting of user input
  * every user-supplied value (dates, filter values) is a bound parameter
  * the request is validated first: known metric, allowed dimensions, budget comparisons only on
    dimensions the budget has, at most two breakdowns
Semantics:
  * each base aggregate becomes a CTE over its gold fact, filtered to the period, then joined on
    the breakdown keys; ratios are ratio of totals with NULLIF (zero base -> NULL, shown as "n/a")
  * comparisons: prior_period (same length, immediately before), prior_year (12 months earlier),
    target (the metric's budget metric, same period). Month keys of a shifted comparison are
    moved forward so each month lines up with the month it's compared to.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from psycopg import sql

from insightflow.metrics.periods import Period
from insightflow.metrics.registry import MONTH, AggregateMetric, Catalogue, DifferenceMetric, RatioMetric

Comparison = Literal["none", "prior_period", "prior_year", "target"]
COMPARISONS = ("none", "prior_period", "prior_year", "target")
MAX_BREAKDOWNS = 2


class RequestError(ValueError):
    """The request can't be answered as asked (shown to the user, with what *is* possible)."""


@dataclass
class MetricRequest:
    metric_id: str
    period: Period
    breakdown: list[str] = field(default_factory=list)
    filters: dict[str, list[str]] = field(default_factory=dict)
    comparison: Comparison = "none"


@dataclass
class CompiledQuery:
    query: sql.Composed
    params: dict
    key_columns: list[str]              # output columns for the breakdown keys
    comparison_period: Period | None
    comparison_metric: str | None


def validate(cat: Catalogue, req: MetricRequest) -> None:
    m = cat.get(req.metric_id)
    req.metric_id = m.id
    dims = cat.dimensions(m.id)
    if req.comparison not in COMPARISONS:
        raise RequestError(f"Unknown comparison '{req.comparison}'. Use one of: {', '.join(COMPARISONS)}.")
    if len(req.breakdown) > MAX_BREAKDOWNS:
        raise RequestError(f"At most {MAX_BREAKDOWNS} breakdowns are supported.")
    if len(set(req.breakdown)) != len(req.breakdown):
        raise RequestError("Each breakdown can only be used once.")
    for d in req.breakdown:
        if d not in dims:
            raise RequestError(f"{m.name} can't be broken down by '{d}'. Available: {', '.join(dims)}.")
    for d, values in req.filters.items():
        if d == MONTH:
            raise RequestError("Filter months with the period, not a month filter.")
        if d not in dims:
            raise RequestError(f"{m.name} can't be filtered by '{d}'. Available: {', '.join(dims[1:])}.")
        if not values:
            raise RequestError(f"The filter on '{d}' has no values.")
    if req.comparison == "target":
        if not m.target:
            raise RequestError(f"{m.name} has no budget linked, so it can't be compared with budget.")
        tdims = cat.dimensions(m.target)
        bad = [d for d in [*req.breakdown, *req.filters] if d not in tdims]
        if bad:
            raise RequestError(f"The budget isn't split by {', '.join(sorted(set(bad)))}, so {m.name} can't be "
                               f"compared with budget that way. Budget is available by: {', '.join(tdims)}.")


def _agg_sql(a: AggregateMetric, col: sql.Composable | None) -> sql.Composable:
    if a.agg == "count_rows":
        return sql.SQL("COUNT(*)")
    fn = {"sum": "SUM({})", "avg": "AVG({})", "count_distinct": "COUNT(DISTINCT {})"}[a.agg]
    return sql.SQL(fn).format(col)


def _block(cat: Catalogue, prefix: str, metric_id: str, breakdown: list[str], filters: dict[str, list[str]],
           shift_param: str | None, params: dict) -> tuple[list[sql.Composable], list[str]]:
    """CTEs computing `metric_id` for the period in params[prefix_start/end], keyed by `breakdown`.
    Returns (ctes, key column names); the last CTE is named `prefix` with columns keys..., value, n."""
    keys = [f"k_{d}" for d in breakdown]
    ctes: list[sql.Composable] = []
    bases = cat.base_aggregates(metric_id)
    for i, a in enumerate(bases):
        fact = cat.facts[a.fact]
        f = sql.Identifier("f")
        month = sql.SQL("{}.{}").format(f, sql.Identifier(fact.month_column))
        key_exprs = []
        for d, k in zip(breakdown, keys, strict=True):
            if d == MONTH:
                expr = month if not shift_param else sql.SQL("({} + make_interval(months => {}))::date").format(
                    month, sql.Placeholder(shift_param))
            else:
                expr = sql.SQL("{}.{}").format(f, sql.Identifier(fact.dimensions[d]))
            key_exprs.append(sql.SQL("{} AS {}").format(expr, sql.Identifier(k)))
        where = [sql.SQL("{} BETWEEN {}::date AND {}::date").format(
            month, sql.Placeholder(f"{prefix}_start"), sql.Placeholder(f"{prefix}_end"))]
        for j, w in enumerate(a.where):
            p = f"{prefix}_b{i}_w{j}"
            params[p] = list(w.values)
            where.append(sql.SQL("{}.{} = ANY({})").format(f, sql.Identifier(fact.dimensions[w.dimension]),
                                                          sql.Placeholder(p)))
        for d, values in filters.items():
            p = f"filter_{d}"
            params[p] = list(values)
            where.append(sql.SQL("{}.{} = ANY({})").format(f, sql.Identifier(fact.dimensions[d]),
                                                          sql.Placeholder(p)))
        col = sql.SQL("{}.{}").format(f, sql.Identifier(a.column)) if a.column else None
        select = [*key_exprs, sql.SQL("{} AS v").format(_agg_sql(a, col)), sql.SQL("COUNT(*) AS n")]
        body = sql.SQL("SELECT {} FROM {} AS f WHERE {}").format(
            sql.SQL(", ").join(select), sql.Identifier("gold", a.fact), sql.SQL(" AND ").join(where))
        if keys:
            body = sql.SQL("{} GROUP BY {}").format(body, sql.SQL(", ").join(
                sql.SQL(str(n)) for n in range(1, len(keys) + 1)))
        ctes.append(sql.SQL("{} AS ({})").format(sql.Identifier(f"{prefix}_b{i}"), body))

    names = {a.id: f"{prefix}_b{i}" for i, a in enumerate(bases)}

    def expr(mid: str) -> sql.Composable:
        m = cat.by_id[mid]
        if isinstance(m, AggregateMetric):
            return sql.SQL("{}.v").format(sql.Identifier(names[m.id]))
        if isinstance(m, RatioMetric):
            return sql.SQL("({}::numeric / NULLIF({}, 0))").format(expr(m.numerator), expr(m.denominator))
        assert isinstance(m, DifferenceMetric)
        return sql.SQL("(COALESCE({}, 0) - COALESCE({}, 0))").format(expr(m.a), expr(m.b))

    tables = [sql.Identifier(names[a.id]) for a in bases]
    if keys:
        using = sql.SQL(", ").join(map(sql.Identifier, keys))
        frm = tables[0]
        for t in tables[1:]:
            frm = sql.SQL("{} FULL OUTER JOIN {} USING ({})").format(frm, t, using)
        key_cols = [sql.Identifier(k) for k in keys]
    else:
        frm = sql.SQL(" CROSS JOIN ").join(tables)
        key_cols = []
    n_expr = sql.SQL(" + ").join(sql.SQL("COALESCE({}.n, 0)").format(t) for t in tables)
    combine = sql.SQL("SELECT {} FROM {}").format(
        sql.SQL(", ").join([*key_cols, sql.SQL("{} AS value").format(expr(metric_id)),
                            sql.SQL("{} AS n").format(n_expr)]), frm)
    ctes.append(sql.SQL("{} AS ({})").format(sql.Identifier(prefix), combine))
    return ctes, keys


def compile_request(cat: Catalogue, req: MetricRequest) -> CompiledQuery:
    validate(cat, req)
    params: dict = {"cur_start": f"{req.period.start}-01", "cur_end": f"{req.period.end}-01"}
    ctes, keys = _block(cat, "cur", req.metric_id, req.breakdown, req.filters, None, params)

    cmp_period, cmp_metric = None, None
    if req.comparison in ("prior_period", "prior_year"):
        shift = req.period.months if req.comparison == "prior_period" else 12
        cmp_period = req.period.shift(-shift)
        params.update({"cmp_start": f"{cmp_period.start}-01", "cmp_end": f"{cmp_period.end}-01", "cmp_shift": shift})
        cmp_metric = req.metric_id
        more, _ = _block(cat, "cmp", req.metric_id, req.breakdown, req.filters, "cmp_shift", params)
        ctes += more
    elif req.comparison == "target":
        cmp_period = req.period
        cmp_metric = cat.get(req.metric_id).target
        params.update({"cmp_start": params["cur_start"], "cmp_end": params["cur_end"]})
        more, _ = _block(cat, "cmp", cmp_metric, req.breakdown, req.filters, None, params)
        ctes += more

    key_ids = [sql.Identifier(k) for k in keys]
    if cmp_metric:
        cols = [*key_ids, sql.SQL("cur.value AS value"), sql.SQL("cmp.value AS comparison_value"),
                sql.SQL("cur.value - cmp.value AS variance"),
                sql.SQL("(cur.value - cmp.value) / NULLIF(abs(cmp.value), 0) AS variance_pct"),
                sql.SQL("COALESCE(cur.n, 0) AS rows_used")]
        frm = (sql.SQL("cur FULL OUTER JOIN cmp USING ({})").format(sql.SQL(", ").join(key_ids)) if keys
               else sql.SQL("cur CROSS JOIN cmp"))
    else:
        cols = [*key_ids, sql.SQL("cur.value AS value"), sql.SQL("COALESCE(cur.n, 0) AS rows_used")]
        frm = sql.SQL("cur")
    if not keys:
        order = sql.SQL("")
    elif MONTH in req.breakdown:
        order = sql.SQL(" ORDER BY {}").format(sql.SQL(", ").join(key_ids))
    else:
        order = sql.SQL(" ORDER BY value DESC NULLS LAST, {}").format(sql.SQL(", ").join(key_ids))
    query = sql.SQL("WITH {}\nSELECT {}\nFROM {}{}").format(
        sql.SQL(",\n").join(ctes), sql.SQL(", ").join(cols), frm, order)
    return CompiledQuery(query, params, keys, cmp_period, cmp_metric)
