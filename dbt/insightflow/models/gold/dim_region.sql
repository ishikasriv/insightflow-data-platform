-- Sales regions (shared by every source report).
select region from {{ ref('ref_regions') }}
