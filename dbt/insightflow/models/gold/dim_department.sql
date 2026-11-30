-- Departments seen in the expense ledger.
select distinct department from {{ ref('slv_expense_postings') }}
