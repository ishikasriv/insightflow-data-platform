# Data lineage

Generated from dbt's manifest by `insightflow lineage`; regenerate after changing models.

Each arrow means "is built from". Bronze tables are loaded by the Python bronze loader; everything to the right is built by dbt. `int_*__typed` models are the silver parsing step (compiled into the silver tables, not stored separately).

59 data-quality tests run between these layers; results are stored per run in `ops.dq_results`.

```mermaid
flowchart LR
  subgraph bronze["Bronze (raw, as received)"]
    n30["bronze.budget_fy"]
    n31["bronze.expenses_ledger"]
    n32["bronze.margin_report"]
    n33["bronze.operations_monthly"]
    n34["bronze.revenue_invoices"]
  end
  subgraph seed["Reference data"]
    n27["ref_budget_lines"]
    n28["ref_products"]
    n29["ref_regions"]
  end
  subgraph silver["Silver (typed, cleaned, quarantined)"]
    n14["int_budget__typed"]
    n15["int_expenses__typed"]
    n16["int_margin__typed"]
    n17["int_operations__typed"]
    n18["int_revenue__typed"]
    n20["slv_budget_lines"]
    n21["slv_expense_postings"]
    n22["slv_margin_lines"]
    n23["slv_operations_monthly"]
    n24["slv_quarantine"]
    n25["slv_removed_rows"]
    n26["slv_revenue_lines"]
  end
  subgraph gold["Gold (star schema)"]
    n0["dim_budget_line"]
    n1["dim_channel"]
    n2["dim_customer"]
    n3["dim_date"]
    n4["dim_department"]
    n5["dim_expense_category"]
    n6["dim_product"]
    n7["dim_region"]
    n8["dim_warehouse"]
    n9["fct_budget_monthly"]
    n10["fct_expense"]
    n11["fct_margin_line"]
    n12["fct_operations_monthly"]
    n13["fct_sales_line"]
    n19["recon_net_sales_monthly"]
  end
  n27 --> n0
  n26 --> n1
  n26 --> n2
  n20 --> n3
  n21 --> n3
  n26 --> n3
  n21 --> n4
  n21 --> n5
  n28 --> n6
  n29 --> n7
  n23 --> n8
  n20 --> n9
  n21 --> n10
  n6 --> n11
  n22 --> n11
  n23 --> n12
  n6 --> n13
  n26 --> n13
  n27 --> n14
  n29 --> n14
  n30 --> n14
  n29 --> n15
  n31 --> n15
  n28 --> n16
  n29 --> n16
  n32 --> n16
  n29 --> n17
  n33 --> n17
  n28 --> n18
  n29 --> n18
  n34 --> n18
  n11 --> n19
  n13 --> n19
  n14 --> n20
  n15 --> n21
  n16 --> n22
  n17 --> n23
  n14 --> n24
  n15 --> n24
  n16 --> n24
  n17 --> n24
  n18 --> n24
  n14 --> n25
  n15 --> n25
  n16 --> n25
  n17 --> n25
  n18 --> n25
  n18 --> n26
```
