-- Margin report lines (net sales and cost of goods sold per invoice line): typed, de-duplicated, valid.
select invoice_date, invoice_no, region, product, net_sales, cogs,
       _dq_flags, _batch_id, _source_file, _source_row_number
from {{ ref('int_margin__typed') }}
where _copy_no = 1 and quarantine_reason is null
