-- Rows that could not be trusted, with the reason. Nothing is silently dropped:
-- bronze rows = silver rows + quarantined rows + removed rows (duplicates, superseded) per source.
{% set sources = [('revenue_invoices', 'int_revenue__typed'), ('margin_report', 'int_margin__typed'),
                  ('operations_monthly', 'int_operations__typed'), ('expenses_ledger', 'int_expenses__typed'),
                  ('budget_fy', 'int_budget__typed')] %}
{% for src, model in sources %}
select '{{ src }}'::text as source, _batch_id, _source_file, _source_row_number, _row_hash,
       quarantine_reason as reason_code, _raw as raw_values
from {{ ref(model) }}
where _copy_no = 1 and quarantine_reason is not null
{% if not loop.last %}union all{% endif %}
{% endfor %}
