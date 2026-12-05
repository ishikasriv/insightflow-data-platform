-- Warehouses and the region they serve.
select distinct warehouse, region from {{ ref('slv_operations_monthly') }}
