import auth
import lib
import result_view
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
        with lib.as_app() as conn:
            st.session_state.metric_result = run_metric(conn, metric_id, period, by, filters, CMP[cmp_label],
                                                        user=auth.viewer().email, log=go)
        st.session_state.metric_error = None
    except (RequestError, ValueError) as e:
        st.session_state.metric_result, st.session_state.metric_error = None, str(e)
    st.session_state.metric_key = key
    st.session_state.pop("metrics_ryo", None)

if st.session_state.get("metric_error"):
    st.warning(st.session_state.metric_error)
    st.stop()
r = st.session_state.get("metric_result")
if r is None:
    st.stop()
result_view.render(r, cat, "metrics")
