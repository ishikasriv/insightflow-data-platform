# Confidence: how we know the numbers are right

"What is the confidence rate of this platform?" is answered with **three measured numbers, never one invented percentage**. Each comes from a stored run that anyone can re-run.

| # | Number | What it measures | Where it comes from | Current (local data, Jul 2024–Aug 2026) |
|---|---|---|---|---|
| 1 | **Metric accuracy** | Do the platform's numbers match an independent calculation? | `insightflow benchmark` → `ops.benchmark_runs` | **100%: 35 of 35 cases**, 186 values checked; 3 cases skipped until Sep 2026 is loaded |
| 2 | **Data-quality score** | Did the data pass its checks when the number was produced? | `insightflow pipeline` → `ops.dq_results`, `ops.pipeline_runs.quality_score` | **99.4%: 58 of 59 checks passed**, 0 failed |
| 3 | **Reconciliation status** | Do the source reports agree with each other? | `ops.reconciliation` | **1 open difference** (planted): Aug 2026 APAC net sales differ by £49,381.08 between the revenue and margin reports |

With the Sep 2026 file also loaded (as in the automated tests), the benchmark covers **38 of 38 cases**.

## 1. Metric accuracy: the benchmark
- **The platform side** is exactly what users see: metric layer → one SQL statement on gold.
- **The truth side** is `evaluation/ground_truth.py`: plain Python reading the **raw CSV files**.
  - It has its own date and currency parsing and duplicate removal.
  - It shares **no code** with the platform: no SQL, no dbt, no imports.
  - It was written from the definitions in [metric-layer.md](metric-layer.md), not from the SQL.
- **The cases** (`evaluation/metric_cases.yaml`) cover:
  - every formula type: sum, avg, count, count distinct, ratio, difference, filtered aggregates
  - fiscal months, quarters and years
  - single and two-level breakdowns, including month
  - filters
  - comparisons with budget, prior year and prior period
- **Tolerance:** £0.005 for money and counts; 1e-7 for ratios. Breakdowns must return the same set of keys.
- **Guardrails:**
  - The benchmark **refuses to run** unless the database was loaded with exactly the files the ground truth reads (checked by sha256).
  - Cases needing data that isn't loaded are **skipped and reported as skipped**, never counted as passes.
- **Negative control:** an automated test adds **1p to one invoice line in gold**, and the benchmark fails on that exact case. A benchmark that can't fail proves nothing.

**What it does not prove.** The same author wrote both sides, so a misunderstanding of a *definition* could be shared. That risk is reduced by writing definitions first (in plain English) and by the planted scenarios landing where expected. It is stated openly rather than hidden. The next step is hand-checking 5 anchor values in a spreadsheet; this is not done yet.

## 2. Data quality
59 checks, each error severity (the data is wrong, so the run fails) or warn severity (a human should look). See [data-quality.md](data-quality.md).

The quality score weights error checks 3 and warnings 1, and is always shown with the plain "n of m passed".

## 3. Reconciliation
Net sales by month and region are compared between the revenue report and the margin report, with a tolerance of max(£1, 0.5%). Differences are never silently resolved: someone has to acknowledge them with a reason, and the acknowledgement reopens if the numbers change.

## Every number carries its own evidence
Each metric result includes a receipt with:
- the definition and formula
- the gold tables and source files
- the resolved period, filters and comparison
- rows used
- the exact SQL plus a runnable copy
- the catalogue version
- the **pipeline run and its quality score**

It's logged in `audit.query_log`. "Is this number right?" becomes "here's the query, the data run, and the checks it passed".

## Re-run it yourself
```bash
make pipeline        # load + build + 59 checks
make dq-report       # data-quality score and open differences
make benchmark       # metric accuracy vs the independent calculation
```
