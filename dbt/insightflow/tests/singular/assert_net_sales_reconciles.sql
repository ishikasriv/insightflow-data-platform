-- Revenue report and margin report must agree on net sales by month and region (within tolerance).
-- Warn, not error: a difference is a business question for the report owners, not a pipeline bug.
-- Returns the open differences.
{{ config(severity='warn') }}
select * from {{ ref('recon_net_sales_monthly') }} where status = 'open'
