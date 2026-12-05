-- Grain: one invoice line. Source: margin report (silver). Net sales and cost of goods sold.
select
    m.invoice_no,
    m.invoice_date,
    date_trunc('month', m.invoice_date)::date as month_start,
    m.region,
    m.product,
    p.category,
    m.net_sales,
    m.cogs,
    m._dq_flags,
    m._batch_id,
    m._source_file,
    m._source_row_number
from {{ ref('slv_margin_lines') }} m
join {{ ref('dim_product') }} p on p.product = m.product
