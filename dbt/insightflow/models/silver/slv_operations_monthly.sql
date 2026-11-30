-- Monthly warehouse operations: typed, valid. One row per month and warehouse.
-- headcount is a month-end snapshot (semi-additive): never sum it across months.
select date_trunc('month', month_start)::date as month_start, region, warehouse,
       orders_received::integer as orders_received, orders_shipped::integer as orders_shipped,
       shipped_on_time::integer as shipped_on_time, returns::integer as returns, headcount::integer as headcount,
       _dq_flags, _batch_id, _source_file, _source_row_number
from {{ ref('int_operations__typed') }}
where _copy_no = 1 and quarantine_reason is null
