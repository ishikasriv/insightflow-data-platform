-- Grain: one month x warehouse. Source: operations report (silver).
-- orders_* and returns are additive; headcount is a month-end snapshot (semi-additive:
-- average or take the last month across time, never sum).
select
    month_start, region, warehouse,
    orders_received, orders_shipped, shipped_on_time, returns, headcount,
    _dq_flags, _batch_id, _source_file, _source_row_number
from {{ ref('slv_operations_monthly') }}
