-- Rows deliberately left out of silver that are not errors:
--   DUPLICATE   an exact copy of an earlier row (same raw values, same _row_hash)
--   SUPERSEDED  an older budget row replaced by a later batch for the same month, region and line
{% set sources = [('revenue_invoices', 'int_revenue__typed'), ('margin_report', 'int_margin__typed'),
                  ('operations_monthly', 'int_operations__typed'), ('expenses_ledger', 'int_expenses__typed'),
                  ('budget_fy', 'int_budget__typed')] %}
{% for src, model in sources %}
select '{{ src }}'::text as source, _batch_id, _source_file, _source_row_number, _row_hash,
       'DUPLICATE'::text as removal_reason
from {{ ref(model) }}
where _copy_no > 1
union all
{% endfor %}
select 'budget_fy'::text, _batch_id, _source_file, _source_row_number, _row_hash, 'SUPERSEDED'::text
from {{ ref('int_budget__typed') }}
where _version_rank > 1
