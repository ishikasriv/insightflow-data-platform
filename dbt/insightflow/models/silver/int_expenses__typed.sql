{{ config(materialized='ephemeral') }}
with ranked as (
    select b.*, row_number() over (partition by b._row_hash
                                   order by b._loaded_at, b._batch_id, b._source_row_number) as _copy_no
    from {{ source('bronze', 'expenses_ledger') }} b
),
typed as (
    select
        silver.parse_date_mixed(posting_date) as posting_date,
        nullif(btrim(region), '')             as region,
        nullif(btrim(department), '')         as department,
        nullif(btrim(category), '')           as expense_category,   -- conformed name: not product category
        nullif(btrim(supplier), '')           as supplier,
        silver.parse_money(amount)            as amount,
        array_remove(array[
            case when silver.is_dmy_date(posting_date) then 'DATE_DMY_COERCED' end,
            case when silver.is_currency_text(amount) then 'CURRENCY_TEXT_COERCED' end], null) as _dq_flags,
        jsonb_build_object('posting_date', posting_date, 'region', region, 'department', department,
            'category', category, 'supplier', supplier, 'amount', amount) as _raw,
        _batch_id, _source_file, _source_row_number, _row_hash, _loaded_at, _copy_no
    from ranked
)
select t.*,
    case
        when t.region is null or t.department is null or t.expense_category is null then 'REQUIRED_MISSING'
        when t.posting_date is null                                                  then 'DATE_UNPARSEABLE'
        when t.amount is null                                                        then 'NUMBER_UNPARSEABLE'
        when r.region is null                                                        then 'UNKNOWN_REGION'
    end as quarantine_reason
from typed t
left join {{ ref('ref_regions') }} r on r.region = t.region
