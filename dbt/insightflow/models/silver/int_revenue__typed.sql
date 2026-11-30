{{ config(materialized='ephemeral') }}
{#- Every bronze revenue row, parsed and judged once. Downstream:
      slv_revenue_lines   rows with quarantine_reason IS NULL and _copy_no = 1
      slv_quarantine      rows with a quarantine_reason (first copy only)
      slv_removed_rows    exact duplicates (_copy_no > 1)  -#}
with ranked as (
    select
        b.*,
        row_number() over (partition by b._row_hash
                           order by b._loaded_at, b._batch_id, b._source_row_number) as _copy_no
    from {{ source('bronze', 'revenue_invoices') }} b
),

typed as (
    select
        silver.parse_date_mixed(invoice_date)       as invoice_date,
        nullif(btrim(invoice_no), '')                as invoice_no,
        nullif(btrim(customer_id), '')               as customer_id,
        nullif(btrim(region), '')                    as region,
        nullif(btrim(product), '')                   as product,
        nullif(btrim(category), '')                  as category,
        nullif(btrim(channel), '')                   as channel,
        silver.parse_money(quantity)                 as quantity,
        silver.parse_money(unit_price)               as unit_price,
        silver.parse_money(gross_sales)              as gross_sales,
        silver.parse_money(discount)                 as discount,
        silver.parse_money(net_sales)                as net_sales,
        array_remove(array[
            case when silver.is_dmy_date(invoice_date) then 'DATE_DMY_COERCED' end,
            case when silver.is_currency_text(quantity) or silver.is_currency_text(unit_price)
                   or silver.is_currency_text(gross_sales) or silver.is_currency_text(discount)
                   or silver.is_currency_text(net_sales) then 'CURRENCY_TEXT_COERCED' end
        ], null)                                     as _dq_flags,
        -- raw values kept for the quarantine record
        jsonb_build_object('invoice_date', invoice_date, 'invoice_no', invoice_no, 'customer_id', customer_id,
            'region', region, 'product', product, 'category', category, 'channel', channel,
            'quantity', quantity, 'unit_price', unit_price, 'gross_sales', gross_sales,
            'discount', discount, 'net_sales', net_sales) as _raw,
        _batch_id, _source_file, _source_row_number, _row_hash, _loaded_at, _copy_no
    from ranked
)

select
    t.*,
    case
        when t.invoice_no is null or t.customer_id is null or t.region is null or t.product is null
            then 'REQUIRED_MISSING'
        when t.invoice_date is null                              then 'DATE_UNPARSEABLE'
        when t.quantity is null or t.unit_price is null or t.gross_sales is null
          or t.discount is null or t.net_sales is null           then 'NUMBER_UNPARSEABLE'
        when r.region is null                                    then 'UNKNOWN_REGION'
        when p.product is null                                   then 'UNKNOWN_PRODUCT'
        when t.quantity <= 0                                     then 'NON_POSITIVE_QUANTITY'
    end as quarantine_reason
from typed t
left join {{ ref('ref_regions') }}  r on r.region = t.region
left join {{ ref('ref_products') }} p on p.product = t.product
