import lib
import pandas as pd
import streamlit as st

lib.page_header("Profiling", "What is really in each column: inferred type, missing values, distinct values, "
                             "range, and how many values follow each pattern. Compare bronze (raw) with silver "
                             "(clean).")
if lib.no_data_notice():
    st.stop()

pairs = {"revenue_invoices": "slv_revenue_lines", "margin_report": "slv_margin_lines",
         "operations_monthly": "slv_operations_monthly", "expenses_ledger": "slv_expense_postings",
         "budget_fy": "slv_budget_lines"}
source = st.selectbox("Source report", list(pairs))


def latest_profile(layer: str, table: str) -> pd.DataFrame:
    # bronze: combine the latest profile of every loaded batch; silver: the latest run's profile
    if layer == "bronze":
        return lib.query("""
            SELECT column_name AS column, max(inferred_type) AS type, sum(row_count) AS rows,
                   round(100.0 * sum(null_count) / nullif(sum(row_count), 0), 2) AS "missing %%",
                   max(distinct_count) AS "distinct (max per file)", min(min_value) AS min, max(max_value) AS max,
                   jsonb_object_agg(batch_id::text, pattern_counts) AS patterns
            FROM ops.column_profiles WHERE layer = 'bronze' AND table_name = %s
            GROUP BY column_name, position ORDER BY position""", (table,))
    return lib.query("""
        SELECT column_name AS column, inferred_type AS type, row_count AS rows,
               round(100 * null_pct, 2) AS "missing %%", distinct_count AS distinct, min_value AS min,
               max_value AS max, pattern_counts AS patterns
        FROM ops.column_profiles
        WHERE layer = 'silver' AND table_name = %s
          AND run_id = (SELECT run_id FROM ops.column_profiles WHERE layer = 'silver' AND table_name = %s
                        ORDER BY profiled_at DESC LIMIT 1)
        ORDER BY position""", (table, table))


def merge_patterns(p) -> str:
    if not isinstance(p, dict):
        return ""
    if p and all(isinstance(v, dict) for v in p.values()):   # bronze: one dict per batch
        total: dict[str, int] = {}
        for d in p.values():
            for k, v in d.items():
                total[k] = total.get(k, 0) + v
        p = total
    return ", ".join(f"{k}: {v:,}" for k, v in sorted(p.items(), key=lambda kv: -kv[1]))


bronze_rows = lib.scalar(f'SELECT count(*) FROM bronze."{source}"')          # names from the fixed map above
silver_rows = lib.scalar(f'SELECT count(*) FROM silver."{pairs[source]}"')
cols_n = lib.scalar("""SELECT count(DISTINCT column_name) FROM ops.column_profiles
                       WHERE layer = 'bronze' AND table_name = %s""", (source,))
lib.kpi_cards([
    ("table_rows", "Bronze rows", f"{int(bronze_rows):,}", "as received, every load"),
    ("filter_alt", "Silver rows", f"{int(silver_rows):,}", "typed, cleaned, de-duplicated"),
    ("view_column", "Columns profiled", int(cols_n or 0), "type, gaps, range, patterns"),
])

c1, c2 = st.columns(2)
for col, layer, table in ((c1, "bronze", source), (c2, "silver", pairs[source])):
    with col:
        st.markdown(f"**{layer.title()}** · `{layer}.{table}`")
        df = latest_profile(layer, table)
        if df.empty:
            st.caption("No profile yet.")
            continue
        df["patterns"] = df.patterns.map(merge_patterns)
        st.dataframe(df, hide_index=True, width="stretch")

st.caption("Patterns: iso_date = YYYY-MM-DD · dd/mm/yyyy = UK slash dates (converted in silver) · currency_text = "
           "values like \"£1,234.50\" (converted in silver) · plain_number · text · empty.")
