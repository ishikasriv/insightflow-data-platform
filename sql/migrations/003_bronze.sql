-- Bronze: raw source reports exactly as received.
-- * Every business column is text: nothing is parsed, cast or cleaned here (that's silver's job),
--   so "30/09/2026" and "£1,234.50" are stored exactly as the owner sent them.
-- * Lineage columns on every row trace it back to the file and line it came from:
--     _batch_id           the load (ops.load_batches)
--     _source_file        file name as received
--     _source_row_number  data row number in that file (1 = first row after the header)
--     _row_hash           md5 of the raw values; identical rows share a hash (used to spot duplicates)
--     _extra              any columns the spec doesn't know, kept rather than dropped
--     _loaded_at          load time
-- * Append-only: rows are never updated or deleted; a correction arrives as a new batch.
-- Column lists must match src/insightflow/ingest/source_specs.py (checked by a test).

CREATE TABLE IF NOT EXISTS bronze.revenue_invoices (
    invoice_date text, invoice_no text, customer_id text, region text, product text, category text,
    channel text, quantity text, unit_price text, gross_sales text, discount text, net_sales text,
    _batch_id uuid NOT NULL REFERENCES ops.load_batches (batch_id),
    _source_file text NOT NULL, _source_row_number integer NOT NULL, _row_hash char(32) NOT NULL,
    _extra jsonb, _loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (_batch_id, _source_row_number)
);

CREATE TABLE IF NOT EXISTS bronze.margin_report (
    invoice_date text, invoice_no text, region text, product text, net_sales text, cogs text,
    _batch_id uuid NOT NULL REFERENCES ops.load_batches (batch_id),
    _source_file text NOT NULL, _source_row_number integer NOT NULL, _row_hash char(32) NOT NULL,
    _extra jsonb, _loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (_batch_id, _source_row_number)
);

CREATE TABLE IF NOT EXISTS bronze.operations_monthly (
    month text, region text, warehouse text, orders_received text, orders_shipped text,
    shipped_on_time text, returns text, headcount text,
    _batch_id uuid NOT NULL REFERENCES ops.load_batches (batch_id),
    _source_file text NOT NULL, _source_row_number integer NOT NULL, _row_hash char(32) NOT NULL,
    _extra jsonb, _loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (_batch_id, _source_row_number)
);

CREATE TABLE IF NOT EXISTS bronze.expenses_ledger (
    posting_date text, region text, department text, category text, supplier text, amount text,
    _batch_id uuid NOT NULL REFERENCES ops.load_batches (batch_id),
    _source_file text NOT NULL, _source_row_number integer NOT NULL, _row_hash char(32) NOT NULL,
    _extra jsonb, _loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (_batch_id, _source_row_number)
);

CREATE TABLE IF NOT EXISTS bronze.budget_fy (
    month text, region text, line text, amount text,
    _batch_id uuid NOT NULL REFERENCES ops.load_batches (batch_id),
    _source_file text NOT NULL, _source_row_number integer NOT NULL, _row_hash char(32) NOT NULL,
    _extra jsonb, _loaded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (_batch_id, _source_row_number)
);

COMMENT ON TABLE bronze.revenue_invoices IS 'Raw revenue invoice lines from Priya N. (Revenue), as received.';
COMMENT ON TABLE bronze.margin_report IS 'Raw margin report lines from Tom B. (Margins), as received.';
COMMENT ON TABLE bronze.operations_monthly IS 'Raw monthly warehouse operations from A. Shah (Operations), as received.';
COMMENT ON TABLE bronze.expenses_ledger IS 'Raw expense postings from Lena K. (Cost control), as received.';
COMMENT ON TABLE bronze.budget_fy IS 'Raw monthly budget by region and P&L line from J. Patel (FP&A), as received.';
