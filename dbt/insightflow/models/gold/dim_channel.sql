-- Sales channels seen in the revenue report.
select distinct channel from {{ ref('slv_revenue_lines') }}
