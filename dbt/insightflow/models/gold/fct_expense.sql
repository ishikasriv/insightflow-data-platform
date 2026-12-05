-- Grain: one expense posting. Source: expense ledger (silver). Additive.
select
    posting_date,
    date_trunc('month', posting_date)::date as month_start,
    region, department, expense_category, supplier, amount,
    _dq_flags, _batch_id, _source_file, _source_row_number
from {{ ref('slv_expense_postings') }}
