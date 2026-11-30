-- Customers seen in the revenue report, with their home region (the region most of their lines are in).
select customer_id, home_region, first_invoice_date, last_invoice_date
from (
    select customer_id,
           mode() within group (order by region) as home_region,
           min(invoice_date) as first_invoice_date,
           max(invoice_date) as last_invoice_date
    from {{ ref('slv_revenue_lines') }}
    group by customer_id) c
