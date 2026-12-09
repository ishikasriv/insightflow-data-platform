import lib
import streamlit as st

lib.page_header("InsightFlow Data Platform",
                "Monthly finance source reports → bronze (raw) → silver (clean) → gold (star schema) → "
                "governed metrics with the SQL behind every number.")
if lib.no_data_notice():
    st.stop()

run = lib.latest_run()
bench = lib.query("""SELECT accuracy, passed, failed, skipped, to_char(created_at, 'YYYY-MM-DD HH24:MI') AS run_at
                     FROM ops.benchmark_runs ORDER BY created_at DESC LIMIT 1""")
dq = lib.query("""SELECT count(*) FILTER (WHERE status = 'pass') AS passed, count(*) AS checks,
                         count(*) FILTER (WHERE status IN ('fail', 'error')) AS failed
                  FROM ops.dq_results WHERE run_id = %s""", (run["run_id"],)).iloc[0]
recon = lib.query("""SELECT status, count(*) AS n FROM ops.reconciliation WHERE run_id = %s GROUP BY status""",
                  (run["run_id"],))
open_n = int(recon.loc[recon.status == "open", "n"].sum())
ack_n = int(recon.loc[recon.status == "acknowledged", "n"].sum())
month = lib.scalar("SELECT to_char(max(month_start), 'Mon YYYY') FROM gold.fct_sales_line")

st.subheader("Can I trust these numbers?")
c1, c2, c3 = st.columns(3)
with c1, st.container(border=True):
    if bench.empty:
        st.metric(":material/target: Metric accuracy", "not run", help="Run `make benchmark`.")
    else:
        b = bench.iloc[0]
        st.metric(":material/target: Metric accuracy", lib.fmt_pct(b.accuracy),
                  help="Share of benchmark cases where the platform's SQL matches an independent calculation "
                       "on the raw files.")
        st.caption(f"{b.passed} of {b.passed + b.failed} cases match · {b.skipped} skipped · {b.run_at}")
with c2, st.container(border=True):
    st.metric(":material/verified: Data-quality score", lib.fmt_pct(run["quality_score"]),
              help="Weighted share of checks passed (error checks weigh 3, warnings 1).")
    st.caption(f"{dq.passed} of {dq.checks} checks passed · {dq.failed} failed · run {run['started_at']}")
with c3, st.container(border=True):
    st.metric(":material/balance: Open reconciliation differences", open_n,
              help="Months and regions where two source reports disagree beyond tolerance.")
    st.caption(f"{ack_n} acknowledged · revenue report vs margin report, net sales by month × region")

st.caption(f"Reporting month **{month}** (latest month of actuals). Details: Metrics, Data quality, Reconciliation.")

st.subheader("The layers right now")
layers = lib.query("""
    SELECT 'Bronze' AS layer, 'raw, as received' AS what,
           (SELECT count(*) FROM bronze.revenue_invoices) + (SELECT count(*) FROM bronze.margin_report)
         + (SELECT count(*) FROM bronze.operations_monthly) + (SELECT count(*) FROM bronze.expenses_ledger)
         + (SELECT count(*) FROM bronze.budget_fy) AS rows
    UNION ALL SELECT 'Silver', 'typed, cleaned, de-duplicated',
           (SELECT count(*) FROM silver.slv_revenue_lines) + (SELECT count(*) FROM silver.slv_margin_lines)
         + (SELECT count(*) FROM silver.slv_operations_monthly) + (SELECT count(*) FROM silver.slv_expense_postings)
         + (SELECT count(*) FROM silver.slv_budget_lines)
    UNION ALL SELECT 'Set aside', 'quarantined or removed (duplicates)',
           (SELECT count(*) FROM silver.slv_quarantine) + (SELECT count(*) FROM silver.slv_removed_rows)
    UNION ALL SELECT 'Gold facts', 'star schema the metrics query',
           (SELECT count(*) FROM gold.fct_sales_line) + (SELECT count(*) FROM gold.fct_margin_line)
         + (SELECT count(*) FROM gold.fct_operations_monthly) + (SELECT count(*) FROM gold.fct_expense)
         + (SELECT count(*) FROM gold.fct_budget_monthly)""")
LAYER_ICONS = {"Bronze": "database", "Silver": "filter_alt", "Set aside": "inventory_2", "Gold facts": "star"}
cols = st.columns(len(layers))
for col, row in zip(cols, layers.itertuples(), strict=True):
    with col, st.container(border=True):
        st.metric(f":material/{LAYER_ICONS.get(row.layer, 'table')}: {row.layer}", f"{int(row.rows):,}")
        st.caption(row.what)
st.caption("Bronze = silver + set aside, for every source report, on every run (checked by "
           "`assert_row_count_balance`).")

st.subheader("Source reports loaded")
st.dataframe(lib.query("""
    SELECT file_name AS file, source, gate_status AS gate, rows_loaded AS rows, period_min AS "from",
           period_max AS "to", to_char(loaded_at, 'YYYY-MM-DD HH24:MI') AS loaded
    FROM ops.load_batches WHERE status = 'loaded' ORDER BY loaded_at DESC, file_name"""),
    hide_index=True, width="stretch")
