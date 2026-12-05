"""What each monthly source report must look like before it is allowed into bronze.

These specs drive the pre-load gate (`gate.py`) and, later, the bronze table definitions.
Column names are the exact headers the owners send. Mapping to shared business names
(e.g. `category` -> `expense_category`) happens in silver, not here.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceSpec:
    source: str                 # bronze table name
    file_name: str
    owner: str
    required: list[str]         # columns that must be present
    date_column: str            # the one date column the month is taken from
    numeric: list[str]          # columns that must be (mostly) numbers
    key: list[str] | None = None   # natural key of a row, if any
    description: str = ""
    notes: list[str] = field(default_factory=list)


SPECS: dict[str, SourceSpec] = {
    "revenue_invoices": SourceSpec(
        source="revenue_invoices",
        file_name="revenue_invoices.csv",
        owner="Priya N. (Revenue)",
        required=["invoice_date", "invoice_no", "customer_id", "region", "product", "category", "channel",
                  "quantity", "unit_price", "gross_sales", "discount", "net_sales"],
        date_column="invoice_date",
        numeric=["quantity", "unit_price", "gross_sales", "discount", "net_sales"],
        key=["invoice_no"],
        description="One row per invoice line: customer, product, channel, gross sales, discount and net sales.",
    ),
    "margin_report": SourceSpec(
        source="margin_report",
        file_name="margin_report.csv",
        owner="Tom B. (Margins)",
        required=["invoice_date", "invoice_no", "region", "product", "net_sales", "cogs"],
        date_column="invoice_date",
        numeric=["net_sales", "cogs"],
        key=["invoice_no"],
        description="Net sales and cost of goods sold per invoice line.",
    ),
    "operations_monthly": SourceSpec(
        source="operations_monthly",
        file_name="operations_monthly.csv",
        owner="A. Shah (Operations)",
        required=["month", "region", "warehouse", "orders_received", "orders_shipped", "shipped_on_time",
                  "returns", "headcount"],
        date_column="month",
        numeric=["orders_received", "orders_shipped", "shipped_on_time", "returns", "headcount"],
        key=["month", "warehouse"],
        description="Monthly orders, shipments, on-time shipments, returns and headcount per warehouse.",
        notes=["headcount is a month-end snapshot: never summed across months"],
    ),
    "expenses_ledger": SourceSpec(
        source="expenses_ledger",
        file_name="expenses_ledger.csv",
        owner="Lena K. (Cost control)",
        required=["posting_date", "region", "department", "category", "supplier", "amount"],
        date_column="posting_date",
        numeric=["amount"],
        description="Posted operating expenses by region, department, expense category and supplier.",
    ),
    "budget_fy": SourceSpec(
        source="budget_fy",
        file_name="budget_fy.csv",
        owner="J. Patel (FP&A)",
        required=["month", "region", "line", "amount"],
        date_column="month",
        numeric=["amount"],
        key=["month", "region", "line"],
        description="Monthly budget by region and P&L line (Revenue, COGS, Opex). No product or department.",
    ),
}

BY_FILE: dict[str, SourceSpec] = {s.file_name: s for s in SPECS.values()}
