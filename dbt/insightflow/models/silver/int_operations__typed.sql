{{ config(materialized='ephemeral') }}
with ranked as (
    select b.*, row_number() over (partition by b._row_hash
                                   order by b._loaded_at, b._batch_id, b._source_row_number) as _copy_no
    from {{ source('bronze', 'operations_monthly') }} b
),
typed as (
    select
        silver.parse_date_mixed(month)        as month_start,
        nullif(btrim(region), '')             as region,
        nullif(btrim(warehouse), '')          as warehouse,
        silver.parse_money(orders_received)   as orders_received,
        silver.parse_money(orders_shipped)    as orders_shipped,
        silver.parse_money(shipped_on_time)   as shipped_on_time,
        silver.parse_money(returns)           as returns,
        silver.parse_money(headcount)         as headcount,
        array_remove(array[
            case when silver.is_dmy_date(month) then 'DATE_DMY_COERCED' end], null) as _dq_flags,
        jsonb_build_object('month', month, 'region', region, 'warehouse', warehouse,
            'orders_received', orders_received, 'orders_shipped', orders_shipped,
            'shipped_on_time', shipped_on_time, 'returns', returns, 'headcount', headcount) as _raw,
        _batch_id, _source_file, _source_row_number, _row_hash, _loaded_at, _copy_no
    from ranked
)
select t.*,
    case
        when t.region is null or t.warehouse is null                         then 'REQUIRED_MISSING'
        when t.month_start is null                                           then 'DATE_UNPARSEABLE'
        when t.orders_received is null or t.orders_shipped is null or t.shipped_on_time is null
          or t.returns is null or t.headcount is null                        then 'NUMBER_UNPARSEABLE'
        when r.region is null                                                then 'UNKNOWN_REGION'
    end as quarantine_reason
from typed t
left join {{ ref('ref_regions') }} r on r.region = t.region
