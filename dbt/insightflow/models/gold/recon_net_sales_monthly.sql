-- Cross-report reconciliation: net sales by month and region must agree between the revenue
-- report and the margin report. Flagged ("open") when |diff| > max(abs tolerance, pct tolerance x revenue).
-- Budget is never reconciled against actuals.
{% set pct = var('recon_tolerance_pct') %}{% set abs_tol = var('recon_tolerance_abs') %}
with rev as (
    select month_start, region, sum(net_sales) as value from {{ ref('fct_sales_line') }} group by 1, 2
),
mar as (
    select month_start, region, sum(net_sales) as value from {{ ref('fct_margin_line') }} group by 1, 2
)
select
    'net_sales'::text                                       as measure,
    to_char(coalesce(r.month_start, m.month_start), 'YYYY-MM') as month,
    coalesce(r.region, m.region)                            as region,
    'revenue_invoices'::text                                as source_a,
    'margin_report'::text                                   as source_b,
    round(coalesce(r.value, 0), 2)                          as value_a,
    round(coalesce(m.value, 0), 2)                          as value_b,
    round(coalesce(r.value, 0) - coalesce(m.value, 0), 2)   as diff,
    round((coalesce(r.value, 0) - coalesce(m.value, 0)) / nullif(r.value, 0), 6) as diff_pct,
    case when abs(coalesce(r.value, 0) - coalesce(m.value, 0))
              > greatest({{ abs_tol }}, {{ pct }} * abs(coalesce(r.value, 0)))
         then 'open' else 'ok' end                          as status
from rev r
full outer join mar m on m.month_start = r.month_start and m.region = r.region
