-- Budget lines (Revenue, COGS, Opex).
select budget_line, description from {{ ref('ref_budget_lines') }}
