"""Independent ground truth for the metric benchmark.

Computes expected metric values straight from the raw source CSV files, in plain Python
(standard library only). It deliberately shares NO code with the platform: no SQL, no dbt,
no imports from src/insightflow. It has its own date parsing, currency parsing, duplicate
removal and metric definitions (written from docs/metric-layer.md), so a bug in the SQL
layer cannot also be baked into the expected answer.

Definitions implemented here (keep in sync with docs/metric-layer.md, not with the SQL):
  revenue report : exact duplicate rows counted once; dates ISO or DD/MM/YYYY; "£1,234.50" -> 1234.50
  ratios         : ratio of totals (sum / sum), None when the denominator is 0
  budget         : if a (month, region, line) appears in several files, the last file wins
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from pathlib import Path

ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
DMY = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def month_of(text: str) -> str:
    t = text.strip()
    m = ISO.match(t)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    m = DMY.match(t)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}"
    raise ValueError(f"unparseable date {text!r}")


def money(text: str) -> float:
    t = text.strip()
    neg = t.startswith("(") or "-" in t
    digits = re.sub(r"[^0-9.]", "", t)
    return -float(digits) if neg else float(digits)


def _rows(paths: list[Path]) -> list[dict]:
    out = []
    for p in paths:
        with p.open(encoding="utf-8-sig", newline="") as fh:
            out.extend(csv.DictReader(fh))
    return out


class GroundTruth:
    """Load raw files from one or more folders (e.g. the backfill plus a monthly drop)."""

    def __init__(self, folders: list[Path]):
        def files(name):
            return [f / name for f in folders if (f / name).exists()]

        seen, sales = set(), []
        for r in _rows(files("revenue_invoices.csv")):
            key = tuple(r.values())
            if key in seen:            # exact duplicate row: count once
                continue
            seen.add(key)
            sales.append({"month": month_of(r["invoice_date"]), "region": r["region"], "product": r["product"],
                          "category": r["category"], "channel": r["channel"], "customer": r["customer_id"],
                          "quantity": money(r["quantity"]), "unit_price": money(r["unit_price"]),
                          "gross_sales": money(r["gross_sales"]), "discount": money(r["discount"]),
                          "net_sales": money(r["net_sales"])})
        category = {s["product"]: s["category"] for s in sales}
        margin = [{"month": month_of(r["invoice_date"]), "region": r["region"], "product": r["product"],
                   "category": category[r["product"]], "net_sales": money(r["net_sales"]), "cogs": money(r["cogs"])}
                  for r in _rows(files("margin_report.csv"))]
        ops = [{"month": month_of(r["month"]), "region": r["region"], "warehouse": r["warehouse"],
                **{k: money(r[k]) for k in ("orders_received", "orders_shipped", "shipped_on_time", "headcount")}}
               for r in _rows(files("operations_monthly.csv"))]
        expense = [{"month": month_of(r["posting_date"]), "region": r["region"], "department": r["department"],
                    "expense_category": r["category"], "amount": money(r["amount"])}
                   for r in _rows(files("expenses_ledger.csv"))]
        budget: dict[tuple, dict] = {}
        for r in _rows(files("budget_fy.csv")):           # later files overwrite earlier ones
            rec = {"month": month_of(r["month"]), "region": r["region"], "budget_line": r["line"],
                   "amount": money(r["amount"])}
            budget[(rec["month"], rec["region"], rec["budget_line"])] = rec
        self.tables = {"sales": sales, "margin": margin, "ops": ops, "expense": expense,
                       "budget": list(budget.values())}

        # Base measures: (table, aggregation, field, row condition)
        self.base = {
            "NET_REVENUE": ("sales", "sum", "net_sales", None),
            "GROSS_SALES": ("sales", "sum", "gross_sales", None),
            "DISCOUNTS": ("sales", "sum", "discount", None),
            "UNITS_SOLD": ("sales", "sum", "quantity", None),
            "ACTIVE_CUSTOMERS": ("sales", "distinct", "customer", None),
            "INVOICE_LINES": ("sales", "count", None, None),
            "AVG_UNIT_PRICE": ("sales", "avg", "unit_price", None),
            "MARGIN_NET_SALES": ("margin", "sum", "net_sales", None),
            "COGS": ("margin", "sum", "cogs", None),
            "OPEX": ("expense", "sum", "amount", None),
            "FREIGHT_EXPENSE": ("expense", "sum", "amount", lambda r: r["expense_category"] == "Freight"),
            "ORDERS_RECEIVED": ("ops", "sum", "orders_received", None),
            "ORDERS_SHIPPED": ("ops", "sum", "orders_shipped", None),
            "ORDERS_SHIPPED_ON_TIME": ("ops", "sum", "shipped_on_time", None),
            "AVG_HEADCOUNT": ("ops", "avg", "headcount", None),
            "BUDGET_REVENUE": ("budget", "sum", "amount", lambda r: r["budget_line"] == "Revenue"),
            "BUDGET_COGS": ("budget", "sum", "amount", lambda r: r["budget_line"] == "COGS"),
            "BUDGET_OPEX": ("budget", "sum", "amount", lambda r: r["budget_line"] == "Opex"),
        }
        # Derived measures: ("ratio", numerator, denominator) or ("diff", a, b)
        self.derived = {
            "DISCOUNT_RATE": ("ratio", "DISCOUNTS", "GROSS_SALES"),
            "GROSS_PROFIT": ("diff", "MARGIN_NET_SALES", "COGS"),
            "GROSS_MARGIN_PCT": ("ratio", "GROSS_PROFIT", "MARGIN_NET_SALES"),
            "OPEX_PCT_REVENUE": ("ratio", "OPEX", "NET_REVENUE"),
            "ON_TIME_RATE": ("ratio", "ORDERS_SHIPPED_ON_TIME", "ORDERS_SHIPPED"),
        }
        self.targets = {"NET_REVENUE": "BUDGET_REVENUE", "COGS": "BUDGET_COGS", "OPEX": "BUDGET_OPEX"}

    def months(self) -> set[str]:
        return {r["month"] for r in self.tables["sales"]}

    def value(self, metric: str, start: str, end: str, by: list[str] | None = None,
              filters: dict[str, list[str]] | None = None, shift: int = 0) -> dict[tuple, float | None]:
        """{breakdown key tuple: value}; key () when there is no breakdown. `shift` moves month keys forward."""
        by, filters = by or [], filters or {}
        if metric in self.derived:
            kind, a, b = self.derived[metric]
            va, vb = self.value(a, start, end, by, filters, shift), self.value(b, start, end, by, filters, shift)
            out = {}
            for k in set(va) | set(vb):
                x, y = va.get(k), vb.get(k)
                if kind == "ratio":
                    out[k] = None if (x is None or not y) else x / y
                else:
                    out[k] = (x or 0.0) - (y or 0.0)
            return out
        table, agg, field, cond = self.base[metric]
        groups: dict[tuple, list] = defaultdict(list)
        for r in self.tables[table]:
            if not (start <= r["month"] <= end):
                continue
            if cond and not cond(r):
                continue
            if any(r[d] not in vals for d, vals in filters.items()):
                continue
            key = tuple(_shift(r["month"], shift) if d == "month" else r[d] for d in by)
            groups[key].append(r)
        if not by and () not in groups:
            groups[()] = []
        out = {}
        for k, rs in groups.items():
            if agg == "sum":
                out[k] = sum(r[field] for r in rs) if rs else None
            elif agg == "avg":
                out[k] = sum(r[field] for r in rs) / len(rs) if rs else None
            elif agg == "count":
                out[k] = float(len(rs))
            else:
                out[k] = float(len({r[field] for r in rs}))
        return out


def period_months(text: str) -> tuple[str, str]:
    """Explicit benchmark periods only (fiscal year starts in July): 2026-08, 2026-07..2026-08, FY26, Q4 FY26."""
    t = text.strip().upper().replace(" ", "")
    if re.fullmatch(r"\d{4}-\d{2}", t):
        return t, t
    m = re.fullmatch(r"(\d{4}-\d{2})\.\.(\d{4}-\d{2})", t)
    if m:
        return m.group(1), m.group(2)
    m = re.fullmatch(r"Q([1-4])FY(\d{2})", t)
    if m:
        first = _shift(f"{1999 + int(m.group(2))}-07", (int(m.group(1)) - 1) * 3)
        return first, _shift(first, 2)
    m = re.fullmatch(r"FY(\d{2})", t)
    if m:
        first = f"{1999 + int(m.group(1))}-07"
        return first, _shift(first, 11)
    raise ValueError(f"benchmark periods must be explicit, got {text!r}")


def months_in(start: str, end: str) -> int:
    (ys, ms), (ye, me) = map(int, start.split("-")), map(int, end.split("-"))
    return (ye - ys) * 12 + (me - ms) + 1


def _shift(ym: str, k: int) -> str:
    y, m = map(int, ym.split("-"))
    i = y * 12 + m - 1 + k
    return f"{i // 12}-{i % 12 + 1:02d}"
