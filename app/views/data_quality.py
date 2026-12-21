import charts
import lib
import psycopg
import streamlit as st

from insightflow.pipeline.dbt_runner import manifest

lib.page_header("Data quality", "Every check that ran on the latest pipeline run, the rows that failed, and "
                                "what was quarantined or set aside. Nothing is silently dropped.")
if lib.no_data_notice():
    st.stop()

run = lib.latest_run()
res = lib.query("""SELECT c.layer, c.kind, c.severity, r.status, r.failures, c.model, c.column_name,
                          c.check_id, coalesce(c.description, '') AS description
                   FROM ops.dq_results r JOIN ops.dq_checks c USING (check_id)
                   WHERE r.run_id = %s
                   ORDER BY CASE r.status WHEN 'fail' THEN 0 WHEN 'error' THEN 0 WHEN 'warn' THEN 1 ELSE 2 END,
                            c.layer, c.check_id""", (run["run_id"],))
res["check"] = res.check_id.str.split(".").str[2]
passed, total = int((res.status == "pass").sum()), len(res)

lib.kpi_cards([
    ("verified", "Quality score", lib.fmt_pct(run["quality_score"]), "error checks weigh 3, warnings 1"),
    ("task_alt", "Checks passed", f"{passed} / {total}", "dbt tests on this run"),
    ("warning", "Warnings", int((res.status == "warn").sum()), "need a human look"),
    ("block", "Failed", int(res.status.isin(["fail", "error"]).sum()), "the data is wrong; the run fails"),
])
st.caption(f"Pipeline run {str(run['run_id'])[:8]} · {run['started_at']} · {run['status']}. Score: error checks "
           "weigh 3, warnings 1. Error = the data is wrong (run fails). Warn = needs a human look.")

trend = lib.query("""SELECT to_char(started_at, 'DD Mon HH24:MI') AS run, quality_score * 100 AS score
                     FROM ops.pipeline_runs WHERE quality_score IS NOT NULL ORDER BY started_at""")
if len(trend) > 1:
    charts.trend(trend, "run", "score", height=170, y_title="quality score %", y_domain=(0, 100))

st.subheader("Checks")
show = st.segmented_control("Show", ["Not passing", "All"], default="Not passing")
view = res if show == "All" else res[res.status != "pass"]
st.dataframe(view[["status", "severity", "layer", "kind", "check", "model", "column_name", "failures"]],
             hide_index=True, width="stretch")
if view.empty:
    st.success("All checks passed.")

issues = res[res.status != "pass"]
if not issues.empty:
    pick = st.selectbox("See the rows behind a check", issues.check.tolist())
    uid = issues.loc[issues.check == pick, "check_id"].iloc[0]
    try:
        alias = manifest()["nodes"][uid].get("alias") or pick
        rows = lib.query(f'SELECT * FROM dq_failures."{alias}" LIMIT 200')  # alias from dbt's manifest
        st.dataframe(rows, hide_index=True, width="stretch")
    except (KeyError, FileNotFoundError, psycopg.Error) as e:  # e.g. dbt target cleaned
        st.caption(f"Failing rows not available: {e}")

st.subheader("Rows set aside in silver")
c1, c2 = st.columns(2)
with c1:
    st.markdown("**Quarantined** (couldn't be trusted)")
    q = lib.query("""SELECT source, reason_code, count(*) AS rows FROM silver.slv_quarantine
                     GROUP BY 1, 2 ORDER BY 1, 2""")
    st.dataframe(q, hide_index=True, width="stretch") if not q.empty else st.success("Nothing quarantined.")
with c2:
    st.markdown("**Removed** (not errors: duplicates, superseded budget rows)")
    st.dataframe(lib.query("""SELECT source, removal_reason, count(*) AS rows FROM silver.slv_removed_rows
                              GROUP BY 1, 2 ORDER BY 1, 2"""), hide_index=True, width="stretch")

st.subheader("Repairs made in silver")
st.caption("Values fixed on the way in, counted from each row's `_dq_flags`.")
st.dataframe(lib.query("""
    SELECT 'revenue_invoices' AS source, f AS repair, count(*) AS rows
    FROM silver.slv_revenue_lines, unnest(_dq_flags) f GROUP BY 1, 2
    UNION ALL SELECT 'margin_report', f, count(*) FROM silver.slv_margin_lines, unnest(_dq_flags) f GROUP BY 1, 2
    UNION ALL SELECT 'expenses_ledger', f, count(*) FROM silver.slv_expense_postings, unnest(_dq_flags) f GROUP BY 1, 2
    ORDER BY 1, 2"""), hide_index=True, width="stretch")
