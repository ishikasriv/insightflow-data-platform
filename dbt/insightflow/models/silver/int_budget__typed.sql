{{ config(materialized='ephemeral') }}
{#- Budget rows are versioned by batch: for each (month, region, line) the latest load wins.
    Older rows are "superseded" (kept in bronze, listed in slv_removed_rows). -#}
with ranked as (
    select b.*, row_number() over (partition by b._row_hash
                                   order by b._loaded_at, b._batch_id, b._source_row_number) as _copy_no
    from {{ source('bronze', 'budget_fy') }} b
),
typed as (
    select
        silver.parse_date_mixed(month)  as month_start,
        nullif(btrim(region), '')       as region,
        nullif(btrim(line), '')         as budget_line,
        silver.parse_money(amount)      as amount,
        array_remove(array[
            case when silver.is_dmy_date(month) then 'DATE_DMY_COERCED' end,
            case when silver.is_currency_text(amount) then 'CURRENCY_TEXT_COERCED' end], null) as _dq_flags,
        jsonb_build_object('month', month, 'region', region, 'line', line, 'amount', amount) as _raw,
        _batch_id, _source_file, _source_row_number, _row_hash, _loaded_at, _copy_no
    from ranked
),
judged as (
    select t.*,
        case
            when t.region is null or t.budget_line is null then 'REQUIRED_MISSING'
            when t.month_start is null                     then 'DATE_UNPARSEABLE'
            when t.amount is null                          then 'NUMBER_UNPARSEABLE'
            when r.region is null                          then 'UNKNOWN_REGION'
            when l.budget_line is null                     then 'UNKNOWN_BUDGET_LINE'
        end as quarantine_reason
    from typed t
    left join {{ ref('ref_regions') }}      r on r.region = t.region
    left join {{ ref('ref_budget_lines') }} l on l.budget_line = t.budget_line
)
select j.*,
    case when j.quarantine_reason is null and j._copy_no = 1 then
        row_number() over (partition by (j.quarantine_reason is null and j._copy_no = 1),
                                        date_trunc('month', j.month_start), j.region, j.budget_line
                           order by j._loaded_at desc, j._batch_id desc, j._source_row_number desc)
    end as _version_rank
from judged j
