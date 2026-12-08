"""How a metric result is shown: the number, chart and table, the receipt, the SQL behind it, and
"Run it yourself". Shared by the Metrics page and the Ask page, so an AI answer is shown exactly
like a hand-built one."""
import lib
import pandas as pd
import streamlit as st

from insightflow.metrics.registry import Catalogue
from insightflow.metrics.service import MetricResult


def render(r: MetricResult, cat: Catalogue, key: str) -> None:
    """`key` keeps each page's "Run it yourself" results apart."""
    m = cat.get(r.request.metric_id)
    by = r.request.breakdown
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
            st.dataframe(df.drop(columns=["value"]), hide_index=True, width="stretch")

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

    if st.button("▶ Run it yourself (as the read-only role)", key=f"{key}_ryo_button"):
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
        st.session_state[f"{key}_ryo"] = checks
    for purpose, same, out in st.session_state.get(f"{key}_ryo", []):
        (st.success if same else st.error)(
            f"{purpose.capitalize()}: {'✓ matches the number above' if same else '✗ does NOT match'} "
            f"({len(out)} row{'s' if len(out) != 1 else ''}, run as role `if_readonly`, which can read gold only).")
        st.dataframe(out, hide_index=True, width="stretch")
