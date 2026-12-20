"""How a metric result is shown: the number, chart and table, the receipt, the SQL behind it, and
"Run it yourself". Shared by the Metrics page and the Ask page, so an AI answer is shown exactly
like a hand-built one."""
import charts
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
                    charts.trend(df, "month", "value")
                else:
                    charts.bars(df, chart_x, "value")
            st.dataframe(df.drop(columns=["value"]), hide_index=True, width="stretch")

    with right:
        st.html(_receipt_html(rc))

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

    if st.button("Run it yourself (as the read-only role)", key=f"{key}_ryo_button", icon=":material/play_arrow:",
                 type="primary"):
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


def _receipt_html(rc: dict) -> str:
    """The receipt as a definition list: what the number means, how it's computed, from which data."""
    from html import escape as e
    filters = ", ".join(f"{k} = {v}" for k, v in (rc["filters"] or {}).items()) or "none"
    comps = "".join(f'<div class="if-r-comp"><code>{e(cid)}</code> = <code>{e(f)}</code></div>'
                    for cid, f in rc["components"].items())
    rows = [
        ("Definition", e(rc["definition"])),
        ("Formula", f"<code>{e(rc['formula'])}</code>{comps}"),
        ("Period", e(rc["period"]["label"])),
        ("Filters", e(filters)),
        ("Sources", (f"{e(', '.join(rc['gold_tables']))} <span class='if-r-arrow'>←</span> "
                    f"{e(', '.join(rc['source_files']))}")),
        ("Rows used", f"{rc['rows_used']:,}"),
    ]
    d = rc["data"]
    if d["run_id"]:
        rows.append(("Data", (f"pipeline run <code>{e(str(d['run_id'])[:8])}</code> ({e(str(d['data_as_of']))}), "
                             f"quality score {d['quality_score']:.1%}")))
    body = "".join(f'<div class="if-r-row"><div class="if-r-k">{k}</div><div class="if-r-v">{v}</div></div>'
                   for k, v in rows)
    foot = e(f"Catalogue version {rc['catalogue_version']} · {rc['note']}")
    return (f'<div class="if-receipt"><div class="if-r-head"><span class="if-r-dot"></span>Receipt</div>'
            f'{body}<div class="if-r-foot">{foot}</div></div>')
