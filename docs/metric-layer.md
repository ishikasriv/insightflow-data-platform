# Metric layer: one definition, one SQL statement, one receipt

Every number the platform shows comes from a metric in `metrics/catalogue.yml`, compiled to **one parameterised SQL statement on the gold layer**. The statement is shown to the user with a "runnable" copy they can paste into psql to get the same number.

## How a number is produced
```mermaid
flowchart LR
  R["Request<br/>metric · period · breakdown<br/>filters · comparison"] --> V{"Validate<br/>known metric?<br/>allowed dimensions?<br/>budget dims only?"}
  V -->|no| E["Plain-English refusal<br/>+ what is possible"]
  V -->|yes| C["Compile<br/>identifiers from catalogue<br/>values as parameters"]
  C --> X[("Execute read-only<br/>8 s timeout, on gold")]
  X --> Rc["Result + receipt<br/>SQL · runnable SQL · rows used<br/>sources · catalogue version<br/>pipeline run · quality score"]
  Rc --> L[("audit.query_log")]
```

## Rules the compiler enforces
- **Closed formula types:** `aggregate` (sum, avg, count rows, count distinct, with an optional `where`), `ratio`, `difference`. There is no free-form SQL.
- **Ratios are ratio of totals**, `SUM(a) / NULLIF(SUM(b), 0)`, never an average of ratios. A zero base gives no value, shown as "n/a".
- **Dimensions:** a metric can be broken down or filtered only by dimensions shared by all the facts it uses, plus month. For example, Opex % of revenue only by month and region.
- **Budget comparisons:** only on dimensions the budget has (month, region). Asking for revenue vs budget **by product** is refused with an explanation.
- **Comparisons:** `prior_period` (same length, immediately before), `prior_year` (12 months earlier), `target` (the linked budget metric, same period). In month-by-month comparisons, each month lines up with the month it's compared to.
- **Safety:** table and column names come only from the validated catalogue (`psycopg.sql.Identifier`). Every user value is a bound parameter. Queries run in a read-only transaction with a timeout. "Run it yourself" runs as `if_readonly`, which can read gold and nothing else.
- **Changes are versioned:** the first use of changed catalogue content creates a new version in `ops.metric_catalogue_versions`. Receipts and the audit log record which version produced a number.

## Periods
`2026-08` · `2026-07..2026-09` · `Q1 FY27` · `FY26` · `fytd` · `latest` · `current_quarter` · `last_quarter` · `last_12_months`.

The fiscal year starts in July: FY27 = Jul 2026–Jun 2027, and Q1 FY27 = Jul–Sep 2026. Relative periods are resolved against the reporting month, which is the latest month of actuals in gold. Receipts always show the resolved dates.

## Metric definitions
These are the definitions the independent ground truth (`evaluation/ground_truth.py`) was written from.

| Metric | Definition | Formula | Format |
|---|---|---|---|
| NET_REVENUE | Invoiced sales after discounts (revenue report) | sum of net_sales | £ |
| GROSS_SALES | Invoiced sales before discounts | sum of gross_sales | £ |
| DISCOUNTS | Discounts given on invoices | sum of discount | £ |
| DISCOUNT_RATE | Discounts as a share of gross sales | DISCOUNTS ÷ GROSS_SALES | % |
| UNITS_SOLD | Quantity invoiced | sum of quantity | # |
| ACTIVE_CUSTOMERS | Distinct customers with an invoice in the period | count distinct customer_id | # |
| INVOICE_LINES | Number of invoice lines | count of rows | # |
| AVG_UNIT_PRICE | Simple average unit price across lines | avg of unit_price | £ |
| MARGIN_NET_SALES | Net sales as recorded in the margin report | sum of net_sales (margin report) | £ |
| COGS | Cost of goods sold (margin report) | sum of cogs | £ |
| GROSS_PROFIT | Margin-report net sales minus COGS | MARGIN_NET_SALES − COGS | £ |
| GROSS_MARGIN_PCT | Gross profit as a share of margin-report net sales | GROSS_PROFIT ÷ MARGIN_NET_SALES | % |
| OPEX | All posted operating expenses | sum of amount | £ |
| FREIGHT_EXPENSE | Operating expenses in the Freight category | sum of amount where expense_category = Freight | £ |
| OPEX_PCT_REVENUE | Opex as a share of net revenue | OPEX ÷ NET_REVENUE | % |
| ORDERS_RECEIVED | Orders received by warehouses | sum of orders_received | # |
| ORDERS_SHIPPED | Orders shipped | sum of orders_shipped | # |
| ORDERS_SHIPPED_ON_TIME | Orders shipped on time | sum of shipped_on_time | # |
| ON_TIME_RATE | On-time shipments as a share of shipments | ORDERS_SHIPPED_ON_TIME ÷ ORDERS_SHIPPED | % |
| AVG_HEADCOUNT | Average of month-end warehouse headcount snapshots (never summed across months) | avg of headcount | # |
| BUDGET_REVENUE / BUDGET_COGS / BUDGET_OPEX | Planned amounts by month and region | sum of amount where budget_line = Revenue / COGS / Opex | £ |

Budget links: NET_REVENUE → BUDGET_REVENUE; COGS → BUDGET_COGS; OPEX → BUDGET_OPEX.

## Try it
```bash
uv run insightflow metric NET_REVENUE --period 2026-08 --by region --compare target
uv run insightflow metric DISCOUNT_RATE --period 2026-05..2026-08 --by month --filter region=EMEA --compare prior_year
uv run insightflow metric GROSS_MARGIN_PCT --period FY26 --by category
```
Each prints the numbers, the receipt and the SQL. Paste the SQL into `psql -d insightflow` and you get the same result.
