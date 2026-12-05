-- Every fact table should have data for every month between its first and last month.
-- A gap usually means a monthly file wasn't sent or wasn't loaded. Returns the missing months.
{{ config(severity='warn') }}
{% set facts = [('fct_sales_line', 'month_start'), ('fct_margin_line', 'month_start'),
                ('fct_expense', 'month_start'), ('fct_operations_monthly', 'month_start'),
                ('fct_budget_monthly', 'month_start')] %}
{% for fact, col in facts %}
select '{{ fact }}'::text as fact, m.month::date as missing_month
from (select min({{ col }}) lo, max({{ col }}) hi from {{ ref(fact) }}) b
cross join lateral generate_series(b.lo, b.hi, interval '1 month') as m(month)
where not exists (select 1 from {{ ref(fact) }} f where f.{{ col }} = m.month::date)
{% if not loop.last %}union all{% endif %}
{% endfor %}
