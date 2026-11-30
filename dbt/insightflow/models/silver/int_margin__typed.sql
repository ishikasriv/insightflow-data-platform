{{ config(materialized='ephemeral') }}
with ranked as (
    select b.*, row_number() over (partition by b._row_hash
                                   order by b._loaded_at, b._batch_id, b._source_row_number) as _copy_no
    from {{ source('bronze', 'margin_report') }} b
),
typed as (
    select
        silver.parse_date_mixed(invoice_date) as invoice_date,
        nullif(btrim(invoice_no), '')          as invoice_no,
        nullif(btrim(region), '')              as region,
        nullif(btrim(product), '')             as product,
        silver.parse_money(net_sales)          as net_sales,
        silver.parse_money(cogs)               as cogs,
        array_remove(array[
            case when silver.is_dmy_date(invoice_date) then 'DATE_DMY_COERCED' end,
            case when silver.is_currency_text(net_sales) or silver.is_currency_text(cogs)
                 then 'CURRENCY_TEXT_COERCED' end], null) as _dq_flags,
        jsonb_build_object('invoice_date', invoice_date, 'invoice_no', invoice_no, 'region', region,
            'product', product, 'net_sales', net_sales, 'cogs', cogs) as _raw,
        _batch_id, _source_file, _source_row_number, _row_hash, _loaded_at, _copy_no
    from ranked
)
select t.*,
    case
        when t.invoice_no is null or t.region is null or t.product is null then 'REQUIRED_MISSING'
        when t.invoice_date is null                                        then 'DATE_UNPARSEABLE'
        when t.net_sales is null or t.cogs is null                         then 'NUMBER_UNPARSEABLE'
        when r.region is null                                              then 'UNKNOWN_REGION'
        when p.product is null                                             then 'UNKNOWN_PRODUCT'
    end as quarantine_reason
from typed t
left join {{ ref('ref_regions') }}  r on r.region = t.region
left join {{ ref('ref_products') }} p on p.product = t.product
