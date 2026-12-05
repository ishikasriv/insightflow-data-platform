-- Expense categories (e.g. Salaries, Freight) seen in the expense ledger.
select distinct expense_category from {{ ref('slv_expense_postings') }}
