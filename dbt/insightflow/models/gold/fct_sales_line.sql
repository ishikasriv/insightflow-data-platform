-- Grain: one invoice line. Source: revenue report (silver). Additive measures.
-- Lineage columns trace every line back to its bronze batch, file and row.
select
    s.invoice_no,
    s.invoice_date,
    date_trunc('month', s.invoice_date)::date as month_start,
    s.customer_id,
    s.region,
    s.product,
    p.category,
    s.channel,
    s.quantity,
    s.unit_price,
    s.gross_sales,
    s.discount,
    s.net_sales,
    s._dq_flags,
    s._batch_id,
    s._source_file,
    s._source_row_number
from {{ ref('slv_revenue_lines') }} s
join {{ ref('dim_product') }} p on p.product = s.product
