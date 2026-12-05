-- Rows rejected in silver (unparseable dates or numbers, missing fields, unknown regions/products).
-- Warn: they are excluded from gold and listed with a reason in silver.slv_quarantine.
{{ config(severity='warn') }}
select source, reason_code, _source_file, _source_row_number from {{ ref('slv_quarantine') }}
