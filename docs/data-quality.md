# Data quality: what is checked, where, and why

Data quality is checked at three points. Every result is stored per pipeline run, so you can always answer "was the data good when this number was produced?".

```mermaid
flowchart LR
  F[Source file] -->|1. pre-load gate| B[(Bronze<br/>raw text + lineage)]
  B -->|2. parse, flag, quarantine| S[(Silver<br/>typed + clean)]
  S --> G[(Gold<br/>star schema)]
  S -. 3. dbt tests .-> R[(ops.dq_results<br/>+ quality score)]
  G -. 3. dbt tests .-> R
```

## 1. Pre-load gate (before bronze)
Code: `src/insightflow/ingest/gate.py`. Results: `ops.load_batches.gate_findings`.

| Outcome | Rule | Why |
|---|---|---|
| **Block** | Empty or unknown file; missing required columns; 3+ month-name columns (a summarised report); date column doesn't read as dates (<90%); amount column isn't numeric (<95%); a required column >90% empty | Loading a wrong-shaped file would make every downstream number meaningless |
| **Warn** | Mixed date formats; ambiguous DD/MM vs MM/DD; currency text ("£1,234.50"); exact duplicate rows; a column >20% empty; extra columns | These are fixable, and silver fixes or quarantines them visibly |

Blocked files are recorded with their reasons, but no rows are loaded.

## 2. Silver: repair, flag, quarantine or remove (never silently drop)
Code: `dbt/insightflow/models/silver/`.

| What happens | Example | Where it shows |
|---|---|---|
| **Repaired and flagged** | "30/09/2026" read as 2026-09-30; "£1,234.50" read as 1234.50 | `_dq_flags` on the row: `DATE_DMY_COERCED`, `CURRENCY_TEXT_COERCED` |
| **Quarantined** with a reason | Impossible date, unknown region, non-numeric price, missing required field, non-positive quantity | `silver.slv_quarantine`: `reason_code` plus the raw values as received |
| **Removed (not an error)** | Exact duplicate rows; budget rows superseded by a later budget file | `silver.slv_removed_rows`: `DUPLICATE` / `SUPERSEDED` |

**The balance rule.** For every source, bronze rows = silver rows + quarantined rows + removed rows. This is checked on every run (`assert_row_count_balance`, error severity).

## 3. dbt tests (between silver and gold)
59 tests. Each is **error** severity (the data is wrong: the run fails) or **warn** severity (the data needs a human look: the run succeeds with a warning).

| Check | Applies to | Severity |
|---|---|---|
| `unique`, `not_null` on keys | invoice_no, dimension keys, calendar dates | error |
| `relationships` (every foreign key exists) | facts to dimensions; margin lines to revenue invoices | error |
| `expression_is_true` business rules | net = gross − discount (to the penny); quantity, price > 0; on-time ≤ shipped ≤ received; COGS plausible; amounts > 0; headcount > 0 | error |
| `assert_row_count_balance` | bronze = silver + quarantine + removed, per source | error |
| `assert_no_missing_months` | no month gaps in any fact table | warn |
| `assert_no_quarantined_rows` | anything sitting in quarantine | warn |
| `assert_net_sales_reconciles` | revenue report vs margin report, net sales by month × region; tolerance max(£1, 0.5%) | warn |

Failing rows for each test are kept in the `dq_failures` schema for drill-down (`dbt build --store-failures`).

## Quality score
Score = weighted share of checks passed. Error checks weigh 3, warn checks weigh 1, and skipped checks are ignored.

It is always shown next to the plain count, e.g. "Quality score 99.4%: 58 of 59 checks passed (1 warning, 0 failed)", so a single number never hides which check didn't pass. See `ops.pipeline_runs.quality_score` and `insightflow dq-report`.

## Reconciliation
Copied per run into `ops.reconciliation` (statuses `ok` / `open` / `acknowledged`).

To acknowledge an open difference, a reviewer must give a reason of at least 10 characters. The acknowledgement carries forward to the next run **only if the difference is unchanged**; if the numbers move, it reopens. Approving a report with open differences requires the same (alpha DEC-024, enforced in `audit.approvals`).

**Current state of the sample data:** one open difference, planted on purpose. Aug 2026 APAC net sales are £185,854.71 in the revenue report vs £136,473.63 in the margin report (£49,381.08), because the margin report is missing some APAC invoices.
