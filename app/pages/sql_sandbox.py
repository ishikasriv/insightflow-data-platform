import lib
import psycopg
import streamlit as st

lib.page_header("SQL sandbox", "Query the gold layer directly. Runs as `if_readonly`: it can read gold tables "
                               f"and nothing else, can't change anything, stops after {lib.SANDBOX_TIMEOUT_MS // 1000} s "
                               f"and returns at most {lib.SANDBOX_ROW_LIMIT:,} rows.")
if lib.no_data_notice():
    st.stop()

EXAMPLES = {
    "Net revenue by region, Aug 2026": """SELECT region, SUM(net_sales) AS net_revenue, COUNT(*) AS lines
FROM gold.fct_sales_line
WHERE month_start = DATE '2026-08-01'
GROUP BY region
ORDER BY net_revenue DESC""",
    "Discount rate by region and month (Q1 FY27)": """SELECT d.month_label, s.region,
       ROUND(100 * SUM(s.discount) / NULLIF(SUM(s.gross_sales), 0), 2) AS discount_rate_pct
FROM gold.fct_sales_line s
JOIN gold.dim_date d ON d.date = s.invoice_date
WHERE d.fiscal_quarter_label = 'Q1 FY27'
GROUP BY d.month_start, d.month_label, s.region
ORDER BY d.month_start, s.region""",
    "Revenue report vs margin report, Aug 2026": """SELECT * FROM gold.recon_net_sales_monthly
WHERE month = '2026-08' ORDER BY region""",
    "Opex vs budget by region, FY26": """SELECT e.region, e.opex, b.budget, e.opex - b.budget AS variance
FROM (SELECT region, SUM(amount) AS opex FROM gold.fct_expense
      WHERE month_start BETWEEN DATE '2025-07-01' AND DATE '2026-06-01' GROUP BY region) e
JOIN (SELECT region, SUM(amount) AS budget FROM gold.fct_budget_monthly
      WHERE budget_line = 'Opex' AND month_start BETWEEN DATE '2025-07-01' AND DATE '2026-06-01'
      GROUP BY region) b USING (region)
ORDER BY variance DESC""",
}

ex = st.selectbox("Start from an example", list(EXAMPLES))
sql_text = st.text_area("SQL", EXAMPLES[ex], height=200, key=f"sql_{ex}")
if st.button("Run", type="primary"):
    try:
        df = lib.run_read_only(lib.single_select(sql_text))
        st.caption(f"{len(df):,} row(s)" + (" (limit reached)" if len(df) == lib.SANDBOX_ROW_LIMIT else ""))
        st.dataframe(df, hide_index=True, use_container_width=True)
    except ValueError as e:
        st.warning(str(e))
    except psycopg.errors.InsufficientPrivilege:
        st.error("Permission denied: the sandbox can only read the gold schema.")
    except psycopg.errors.QueryCanceled:
        st.error(f"The query took longer than {lib.SANDBOX_TIMEOUT_MS // 1000} seconds and was stopped.")
    except psycopg.Error as e:
        st.error(f"SQL error: {e.diag.message_primary or e}")

with st.expander("Gold tables and columns"):
    st.dataframe(lib.query("""SELECT table_name AS table, string_agg(column_name, ', ' ORDER BY ordinal_position)
                                     AS columns
                              FROM information_schema.columns WHERE table_schema = 'gold'
                              GROUP BY table_name ORDER BY table_name"""), hide_index=True, use_container_width=True)
