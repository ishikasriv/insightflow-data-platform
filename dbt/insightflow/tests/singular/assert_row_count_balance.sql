-- Nothing is lost between bronze and silver: for every source,
--   bronze rows = silver rows + quarantined rows + removed rows (duplicates, superseded budget rows).
-- Returns the sources that don't balance (should be none).
{{ config(severity='error') }}
with bronze as (
    select 'revenue_invoices' as source, count(*) as n from {{ source('bronze', 'revenue_invoices') }} union all
    select 'margin_report', count(*) from {{ source('bronze', 'margin_report') }} union all
    select 'operations_monthly', count(*) from {{ source('bronze', 'operations_monthly') }} union all
    select 'expenses_ledger', count(*) from {{ source('bronze', 'expenses_ledger') }} union all
    select 'budget_fy', count(*) from {{ source('bronze', 'budget_fy') }}
),
silver as (
    select 'revenue_invoices' as source, count(*) as n from {{ ref('slv_revenue_lines') }} union all
    select 'margin_report', count(*) from {{ ref('slv_margin_lines') }} union all
    select 'operations_monthly', count(*) from {{ ref('slv_operations_monthly') }} union all
    select 'expenses_ledger', count(*) from {{ ref('slv_expense_postings') }} union all
    select 'budget_fy', count(*) from {{ ref('slv_budget_lines') }}
),
quarantined as (select source, count(*) as n from {{ ref('slv_quarantine') }} group by source),
removed as (select source, count(*) as n from {{ ref('slv_removed_rows') }} group by source)
select b.source, b.n as bronze_rows, s.n as silver_rows,
       coalesce(q.n, 0) as quarantined_rows, coalesce(r.n, 0) as removed_rows
from bronze b
join silver s using (source)
left join quarantined q using (source)
left join removed r using (source)
where b.n <> s.n + coalesce(q.n, 0) + coalesce(r.n, 0)
