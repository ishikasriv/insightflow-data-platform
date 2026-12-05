-- Expense postings: typed, valid. The source column "category" is conformed to expense_category.
select posting_date, region, department, expense_category, supplier, amount,
       _dq_flags, _batch_id, _source_file, _source_row_number
from {{ ref('int_expenses__typed') }}
where _copy_no = 1 and quarantine_reason is null
