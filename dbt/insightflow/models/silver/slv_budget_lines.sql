-- Monthly budget by region and P&L line (latest batch wins). Grain: month x region x budget_line.
-- The budget has no product, customer or department: comparisons with budget are only valid by month and region.
select date_trunc('month', month_start)::date as month_start, region, budget_line, amount,
       _dq_flags, _batch_id, _source_file, _source_row_number
from {{ ref('int_budget__typed') }}
where _copy_no = 1 and quarantine_reason is null and _version_rank = 1
