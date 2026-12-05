-- Grain: month x region x budget line. Source: budget (silver, latest batch wins).
-- Only month and region exist here, so any comparison with budget is valid only by month and/or region.
select month_start, region, budget_line, amount, _batch_id, _source_file, _source_row_number
from {{ ref('slv_budget_lines') }}
