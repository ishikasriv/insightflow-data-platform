-- Products and their product category.
select product, category from {{ ref('ref_products') }}
