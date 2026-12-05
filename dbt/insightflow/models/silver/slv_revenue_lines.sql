-- Revenue invoice lines: typed, de-duplicated, valid. One row per invoice line.
-- Repairs made on the way in are listed in _dq_flags (DATE_DMY_COERCED, CURRENCY_TEXT_COERCED).
select
    invoice_date, invoice_no, customer_id, region, product, category, channel,
    quantity::integer as quantity, unit_price, gross_sales, discount, net_sales,
    _dq_flags, _batch_id, _source_file, _source_row_number
from {{ ref('int_revenue__typed') }}
where _copy_no = 1
  and quarantine_reason is null
