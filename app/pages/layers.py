import lib
import streamlit as st

from insightflow.pipeline.lineage import dot

lib.page_header("Layers & lineage", "How every row travels from the file an owner sent to the gold tables the "
                                    "metrics query, and how to trace any single line back.")
if lib.no_data_notice():
    st.stop()

tab_graph, tab_browse, tab_trace = st.tabs(["Lineage graph", "Browse tables", "Trace an invoice line"])

with tab_graph:
    st.caption("Built from dbt's manifest: each arrow means \"is built from\". Bronze is loaded by the Python "
               "loader; everything to the right is built by dbt and tested on every run.")
    try:
        st.graphviz_chart(dot(), use_container_width=True)
    except FileNotFoundError:
        st.info("Run the pipeline once to generate the lineage (dbt manifest).")

with tab_browse:
    tables = lib.query("""SELECT table_schema AS layer, table_name AS name FROM information_schema.tables
                          WHERE table_schema IN ('bronze', 'silver', 'gold') AND table_type = 'BASE TABLE'
                            AND table_name NOT LIKE 'ref\\_%%'
                          ORDER BY CASE table_schema WHEN 'bronze' THEN 1 WHEN 'silver' THEN 2 ELSE 3 END,
                                   table_name""")
    c1, c2 = st.columns([1, 2])
    layer = c1.radio("Layer", ["bronze", "silver", "gold"], horizontal=True)
    names = tables.loc[tables.layer == layer, "name"].tolist()
    name = c2.selectbox("Table", names)
    if name:
        # schema and table come from information_schema above, never from free text
        n = lib.scalar(f'SELECT count(*) FROM "{layer}"."{name}"')
        comment = lib.scalar("SELECT obj_description(%s::regclass, 'pg_class')", (f'"{layer}"."{name}"',))
        st.markdown(f"**{layer}.{name}** · {n:,} rows" + (f" · {comment}" if comment else ""))
        st.dataframe(lib.query(f'SELECT * FROM "{layer}"."{name}" LIMIT 200'), hide_index=True,
                     use_container_width=True)
        st.caption("First 200 rows. Columns starting with _ are lineage/quality metadata.")

with tab_trace:
    st.caption("Pick an invoice line to see it in every layer: gold → silver (with any repairs) → bronze "
               "(exactly as received, with its file and row number).")
    flagged = lib.query("""SELECT invoice_no, array_to_string(_dq_flags, ', ') AS repairs FROM silver.slv_revenue_lines
                           WHERE cardinality(_dq_flags) > 0 ORDER BY invoice_no LIMIT 50""")
    options = flagged.invoice_no.tolist()
    inv = st.selectbox("Invoice line (these had something repaired in silver)", options,
                       format_func=lambda x: f"{x}  ({flagged.set_index('invoice_no')['repairs'][x]})")
    typed = st.text_input("…or type any invoice number", placeholder="INV-50023")
    inv = typed.strip() or inv
    if inv:
        gold = lib.query("""SELECT invoice_no, invoice_date, region, product, category, channel, quantity,
                                   unit_price, gross_sales, discount, net_sales
                            FROM gold.fct_sales_line WHERE invoice_no = %s""", (inv,))
        silver = lib.query("""SELECT invoice_date, gross_sales, net_sales, _dq_flags, _source_file, _source_row_number
                              FROM silver.slv_revenue_lines WHERE invoice_no = %s""", (inv,))
        bronze = lib.query("""SELECT invoice_date, invoice_no, region, gross_sales, net_sales, _source_file,
                                     _source_row_number, _row_hash, b.file_name AS batch_file,
                                     to_char(b.loaded_at, 'YYYY-MM-DD HH24:MI') AS loaded_at
                              FROM bronze.revenue_invoices r JOIN ops.load_batches b ON b.batch_id = r._batch_id
                              WHERE r.invoice_no = %s ORDER BY r._source_row_number""", (inv,))
        if gold.empty and bronze.empty:
            st.warning(f"No invoice line {inv} found.")
        else:
            st.markdown("**Gold** · `gold.fct_sales_line` (what metrics read)")
            st.dataframe(gold, hide_index=True, use_container_width=True)
            st.markdown("**Silver** · `silver.slv_revenue_lines` (typed; repairs listed in `_dq_flags`)")
            st.dataframe(silver, hide_index=True, use_container_width=True)
            st.markdown("**Bronze** · `bronze.revenue_invoices` (raw text, exactly as the owner sent it)")
            st.dataframe(bronze, hide_index=True, use_container_width=True)
            if len(bronze) > 1:
                st.info(f"This line appears {len(bronze)} times in bronze (same `_row_hash`): an exact duplicate. "
                        "Silver keeps the first copy; the rest are listed in `silver.slv_removed_rows`.")
