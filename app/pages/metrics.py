import lib
import pandas as pd
import streamlit as st

from insightflow.metrics import registry
from insightflow.metrics.compiler import RequestError
from insightflow.metrics.service import run_metric

lib.page_header("Metrics", "Governed metrics from the gold layer. Every number shows its receipt and the exact "
                           "SQL that produced it; run that SQL yourself and you get the same number.")
if lib.no_data_notice():
    st.stop()

cat, _, _ = registry.load()
PERIODS = {"Latest month": "latest", "Current quarter (to date)": "current_quarter", "Last quarter": "last_quarter",
           "Fiscal year to date": "fytd", "Last 12 months": "last_12_months", "FY26": "FY26", "Custom…": None}
CMP = {"No comparison": "none", "vs budget": "target", "vs same period last year": "prior_year",
       "vs previous period": "prior_period"}


@st.cache_data(ttl=300, show_spinner=False)
def dim_values(fact: str, column: str) -> list[str]:
    # fact and column come from the validated catalogue
    return lib.query(f'SELECT DISTINCT "{column}"::text AS v FROM gold."{fact}" ORDER BY 1').v.tolist()


with st.container(border=True):
    c1, c2, c3 = st.columns([2, 2, 2])
    metric_id = c1.selectbox("Metric", [m.id for m in cat.metrics],
                             format_func=lambda i: f"{cat.get(i).name}  ({i})",
                             index=[m.id for m in cat.metrics].index("NET_REVENUE"))
    m = cat.get(metric_id)
    c1.caption(m.description)
    period_choice = c2.selectbox("Period", list(PERIODS))
    period = PERIODS[period_choice] or c2.text_input("Period", "2026-07..2026-08",
                                                     help="2026-08 · 2026-07..2026-09 · Q1 FY27 · FY26 · fytd")
    cmp_options = [k for k, v in CMP.items() if v != "target" or m.target]
    cmp_label = c3.selectbox("Compare", cmp_options)
    dims = cat.dimensions(metric_id)
    by = c3.multiselect("Break down by (max 2)", dims, max_selections=2)
    base_fact = cat.base_aggregates(metric_id)[0].fact
    filters: dict[str, list[str]] = {}
    with st.expander("Filters"):
        fcols = st.columns(max(1, len(dims) - 1))
        for col, d in zip(fcols, [d for d in dims if d != "month"], strict=False):
            vals = col.multiselect(d, dim_values(base_fact, cat.facts[base_fact].dimensions[d]))
            if vals:
                filters[d] = vals
    go = st.button("Calculate", type="primary")

key = (metric_id, period, tuple(by), tuple(sorted((k, tuple(v)) for k, v in filters.items())), CMP[cmp_label])
if go or st.session_state.get("metric_key") != key:
    try:
        with lib.pool().connection() as conn:
            st.session_state.metric_result = run_metric(conn, metric_id, period, by, filters, CMP[cmp_label],
                                                        user=lib.user(), log=go)
        st.session_state.metric_error = None
    except (RequestError, ValueError) as e:
        st.session_state.metric_result, st.session_state.metric_error = None, str(e)
    st.session_state.metric_key = key
    st.session_state.pop("ryo", None)

if st.session_state.get("metric_error"):
    st.warning(st.session_state.metric_error)
    st.stop()
r = st.session_state.get("metric_result")
if r is None:
    st.stop()
rc, t = r.receipt, r.total

left, right = st.columns([3, 2])
with left:
    delta_colour = "off" if (not t.change or t.change_is_flat) else ("normal" if m.direction == "up" else "inverse")
    # st.metric picks the arrow from a leading ASCII "-", so the typographic minus is swapped for it here.
    # A change that rounds to zero is shown as plain text instead of a delta (no arrow, no colour).
    delta = None
    if t.change and not t.change_is_flat:
        delta = f"{t.change.replace('−', '-', 1)} vs {t.comparison_display}"
    st.metric(f"{m.name} · {rc['period']['label']}", t.display, delta=delta, delta_color=delta_colour,
              help=rc["comparison"] or None)
    if t.change and t.change_is_flat:
        st.markdown(f"■ {t.change} vs {t.comparison_display} (no change)")
    if rc["comparison"]:
        st.caption(f"Compared with {rc['comparison']}. Green/red follow whether the change is good for this metric.")
    if r.rows:
        df = pd.DataFrame([{**x.keys, "value": x.value, "shown": x.display,
                            **({"comparison": x.comparison_display, "change": x.change} if x.change else {})}
                           for x in r.rows])
        if "month" in by:
            df["month"] = df["month"].str[:7]
        chart_x = by[0]
        if len(by) == 1:
            if chart_x == "month":
                st.line_chart(df, x="month", y="value", height=240)
            else:
                st.bar_chart(df, x=chart_x, y="value", height=240, horizontal=True)
        st.dataframe(df.drop(columns=["value"]), hide_index=True, use_container_width=True)

with right, st.container(border=True):
    st.markdown("**Receipt**")
    st.markdown(f"**Definition:** {rc['definition']}")
    st.markdown(f"**Formula:** `{rc['formula']}`")
    for cid, f in rc["components"].items():
        st.markdown(f"&nbsp;&nbsp;&nbsp;`{cid}` = `{f}`")
    st.markdown(f"**Period:** {rc['period']['label']}")
    st.markdown(f"**Filters:** {', '.join(f'{k} = {v}' for k, v in (rc['filters'] or {}).items()) or 'none'}")
    st.markdown(f"**Sources:** {', '.join(rc['gold_tables'])} ← {', '.join(rc['source_files'])}")
    st.markdown(f"**Rows used:** {rc['rows_used']:,}")
    d = rc["data"]
    if d["run_id"]:
        st.markdown(f"**Data:** pipeline run `{str(d['run_id'])[:8]}` ({d['data_as_of']}), "
                    f"quality score {d['quality_score']:.1%}")
    st.caption(f"Catalogue version {rc['catalogue_version']} · {rc['note']}")

st.subheader("The SQL behind this number")
st.caption("Exactly what ran against gold. Copy it (button at top right of the box) into psql or any SQL tool to "
           "check the number yourself, or use **Run it yourself** below.")
tabs = st.tabs([q["purpose"].capitalize() for q in r.queries])
for tab, q in zip(tabs, r.queries, strict=True):
    with tab:
        st.code(q["runnable_sql"] + ";", language="sql")
        with st.expander("Parameterised form (what the app sends; values travel separately)"):
            st.code(q["sql"], language="sql")
            st.json(q["params"])

if st.button("▶ Run it yourself (as the read-only role)"):
    checks = []
    for q in r.queries:
        out = lib.run_read_only(q["runnable_sql"])
        if q["purpose"] == "total":
            got, want = [float(out.value.iloc[0]) if pd.notna(out.value.iloc[0]) else None], [t.value]
        else:
            got = [float(v) if pd.notna(v) else None for v in out.value]
            want = [x.value for x in r.rows]
        same = len(got) == len(want) and all(
            (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 1e-9)
            for a, b in zip(got, want, strict=True))
        checks.append((q["purpose"], same, out))
    st.session_state.ryo = checks
for purpose, same, out in st.session_state.get("ryo", []):
    (st.success if same else st.error)(
        f"{purpose.capitalize()}: {'✓ matches the number above' if same else '✗ does NOT match'} "
        f"({len(out)} row{'s' if len(out) != 1 else ''}, run as role `if_readonly`, which can read gold only).")
    st.dataframe(out, hide_index=True, use_container_width=True)
