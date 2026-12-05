-- Calendar with the fiscal year (starts in month var('fy_start_month'); FY27 = Jul 2026 - Jun 2027).
-- Covers whole fiscal years from the earliest to the latest date in any source.
{% set fy = var('fy_start_month') %}
with bounds as (
    select min(d) as lo, max(d) as hi from (
        select min(invoice_date) d from {{ ref('slv_revenue_lines') }} union all
        select max(invoice_date)   from {{ ref('slv_revenue_lines') }} union all
        select min(posting_date)   from {{ ref('slv_expense_postings') }} union all
        select max(posting_date)   from {{ ref('slv_expense_postings') }} union all
        select min(month_start)    from {{ ref('slv_budget_lines') }} union all
        select max(month_start)    from {{ ref('slv_budget_lines') }}) x
),
span as (
    select
        make_date(extract(year from lo)::int - case when extract(month from lo) < {{ fy }} then 1 else 0 end, {{ fy }}, 1) as first_day,
        (make_date(extract(year from hi)::int + case when extract(month from hi) >= {{ fy }} then 1 else 0 end, {{ fy }}, 1)
            - interval '1 day')::date as last_day
    from bounds
),
days as (
    select generate_series(first_day, last_day, interval '1 day')::date as date from span
)
select
    date,
    date_trunc('month', date)::date                                   as month_start,
    to_char(date, 'YYYY-MM')                                          as month_key,
    to_char(date, 'Mon YYYY')                                         as month_label,
    extract(year from date)::int                                      as calendar_year,
    extract(month from date)::int                                     as calendar_month,
    (extract(year from date)::int + case when extract(month from date) >= {{ fy }} then 1 else 0 end) as fiscal_year,
    'FY' || right((extract(year from date)::int
        + case when extract(month from date) >= {{ fy }} then 1 else 0 end)::text, 2) as fiscal_year_label,
    ((extract(month from date)::int - {{ fy }} + 12) % 12) / 3 + 1    as fiscal_quarter,
    'Q' || (((extract(month from date)::int - {{ fy }} + 12) % 12) / 3 + 1) || ' FY'
        || right((extract(year from date)::int
        + case when extract(month from date) >= {{ fy }} then 1 else 0 end)::text, 2) as fiscal_quarter_label,
    ((extract(month from date)::int - {{ fy }} + 12) % 12) + 1        as fiscal_month_no
from days
