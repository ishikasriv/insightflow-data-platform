"""Synthetic monthly source reports for Harbourline Components Ltd (sample company).

A seeded Python port of the InsightFlow AI alpha generator (`app/js/sample-data.js`,
`buildSampleFiles`). It produces the five row-level "source reports" a finance team
collects each month, with deliberate data-quality issues and business scenarios, so
profiling, data-quality checks, reconciliation and the metric layer have real things to find.

The random sequence reproduces the JavaScript one (mulberry32 with 32-bit arithmetic,
JS rounding and number formatting), so the same seed gives the same rows as the alpha.

Planted data-quality issues (revenue_invoices.csv only):
  * ~3% of invoice_date values written DD/MM/YYYY instead of ISO
  * ~2% of gross_sales values written as currency text, e.g. "£1,234.50"
  * 24 exact duplicate rows
Planted reconciliation gap:
  * margin_report.csv misses some APAC invoices in Aug 2026
Planted business scenarios (Jul-Sep 2026 = Q1 FY27):
  * EMEA discount rate +6 points
  * EMEA Hydraulics cost ratio +0.05 (margin squeeze)
  * North America on-time shipping rate -11 points (Aug-Sep 2026)
  * APAC freight spend x2.3 (Aug-Sep 2026)
"""
from __future__ import annotations

import argparse
import csv
import io
import math
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

SEED = 20261125
START = (2024, 7)
N_MONTHS = 27  # Jul 2024 - Sep 2026

REGIONS = ["EMEA", "North America", "APAC", "LATAM"]
REGION_W = [0.38, 0.32, 0.2, 0.1]
# name, category, base price, gross margin
PRODUCTS = [
    ("Hex Bolt M8", "Fasteners", 0.42, 0.55), ("Socket Screw M6", "Fasteners", 0.36, 0.5),
    ("Ball Bearing 6204", "Bearings", 3.2, 0.46), ("Roller Bearing 32008", "Bearings", 7.9, 0.48),
    ("Hydraulic Pump HP-20", "Hydraulics", 240, 0.4), ("Pressure Valve PV-3", "Hydraulics", 62, 0.42),
    ("Cable Gland M20", "Electrical", 1.9, 0.52), ("Contactor 25A", "Electrical", 28, 0.44),
    ("Torque Wrench 1/2", "Tools", 85, 0.47), ("Drill Set HSS-19", "Tools", 34, 0.5),
]
CHANNELS = ["Distributor", "Direct", "Online"]
DEPTS = [
    ("Sales", ["Salaries", "Travel", "Commissions"]),
    ("Operations", ["Salaries", "Freight", "Warehouse rent"]),
    ("Finance", ["Salaries", "Software"]),
    ("Marketing", ["Campaigns", "Salaries"]),
]
OWNERS = {
    "revenue_invoices.csv": "Priya N. (Revenue)",
    "margin_report.csv": "Tom B. (Margins)",
    "operations_monthly.csv": "A. Shah (Operations)",
    "expenses_ledger.csv": "Lena K. (Cost control)",
    "budget_fy.csv": "J. Patel (FP&A)",
}

M32 = 0xFFFFFFFF


# ---------- JavaScript-compatible helpers ----------
def _imul(a: int, b: int) -> int:
    """Math.imul, returned as an unsigned 32-bit pattern."""
    return ((a & M32) * (b & M32)) & M32


def mulberry32(seed: int) -> Callable[[], float]:
    s = seed & M32

    def nxt() -> float:
        nonlocal s
        s = (s + 0x6D2B79F5) & M32
        t = s
        t = _imul(t ^ (t >> 15), t | 1)
        t = (t ^ ((t + _imul(t ^ (t >> 7), t | 61)) & M32)) & M32
        return ((t ^ (t >> 14)) & M32) / 4294967296

    return nxt


def js_round(x: float) -> int:
    """Math.round: halves round up (towards +infinity), unlike Python's round()."""
    return math.floor(x + 0.5)


def r2(x: float) -> float:
    return js_round(x * 100) / 100


def js_str(v) -> str:
    """String(v) for the values this generator emits."""
    if v is None:
        return ""
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return repr(v)
    return str(v)


def pick(r: Callable[[], float], arr: Sequence, w: Optional[Sequence[float]] = None):
    if not w:
        return arr[math.floor(r() * len(arr))]
    x, c = r(), 0.0
    for i, item in enumerate(arr):
        c += w[i]
        if x < c:
            return item
    return arr[-1]


def months(start_y: int, start_m: int, n: int) -> List[Tuple[int, int]]:
    out = []
    for i in range(n):
        idx = (start_m - 1) + i
        out.append((start_y + idx // 12, idx % 12 + 1))
    return out


def iso(y: int, m: int, d: int) -> str:
    return f"{y}-{m:02d}-{d:02d}"


def season(m: int) -> float:
    return 1 + 0.12 * math.sin(((m - 1) / 12) * math.pi * 2 + 1.2)


def gbp_text(x: float) -> str:
    """(x).toLocaleString('en-GB', {minimumFractionDigits: 2}) prefixed with £."""
    return f"£{x:,.2f}"


# ---------- generator ----------
Row = List[object]


def build_source_reports(seed: int = SEED) -> Dict[str, Dict[str, object]]:
    """Return {file_name: {"header": [...], "rows": [(ym, row), ...]}} for all 27 months.

    `ym` ("YYYY-MM") is the month each row belongs to, so callers can split the output
    into a backfill and later monthly drops without re-parsing dates.
    """
    r = mulberry32(seed)
    month_list = months(START[0], START[1], N_MONTHS)
    customers = [(f"C{1001 + i}", pick(r, REGIONS, REGION_W)) for i in range(180)]

    rev_h = ["invoice_date", "invoice_no", "customer_id", "region", "product", "category", "channel",
             "quantity", "unit_price", "gross_sales", "discount", "net_sales"]
    mar_h = ["invoice_date", "invoice_no", "region", "product", "net_sales", "cogs"]
    rev: List[Tuple[str, Row]] = []
    mar: List[Tuple[str, Row]] = []
    inv = 50000
    rev_by_rm: Dict[str, float] = {}

    for mi, (y, m) in enumerate(month_list):
        ym = f"{y}-{m:02d}"
        growth = 1 + mi * 0.006
        lines = js_round(420 * season(m) * growth)
        for k in range(lines):
            cid, region = pick(r, customers)
            p = pick(r, PRODUCTS)
            late = mi >= 24  # Jul-Sep 2026
            qty = max(1, js_round((3 if p[2] > 50 else 220) * (0.4 + r() * 1.4)))
            price = r2(p[2] * (0.95 + r() * 0.1))
            gross = r2(qty * price)
            disc_pct = 0.03 + r() * 0.05
            if late and region == "EMEA":
                disc_pct += 0.06  # scenario: EMEA discounting up this quarter
            disc = r2(gross * disc_pct)
            net = r2(gross - disc)
            cost_ratio = 1 - p[3] + (r() - 0.5) * 0.04
            if late and region == "EMEA" and p[1] == "Hydraulics":
                cost_ratio += 0.05  # scenario: EMEA Hydraulics margin squeeze
            cogs = r2(net * cost_ratio)
            d = 1 + math.floor(r() * 28)
            inv += 1
            no = f"INV-{inv}"
            date_str = f"{d:02d}/{m:02d}/{y}" if r() < 0.03 else iso(y, m, d)  # DQ: DD/MM dates
            gross_val = gbp_text(gross) if r() < 0.02 else gross  # DQ: currency text
            channel = pick(r, CHANNELS, [0.55, 0.3, 0.15])
            rev.append((ym, [date_str, no, cid, region, p[0], p[1], channel, qty, price, gross_val, disc, net]))
            if not (y == 2026 and m == 8 and region == "APAC" and k % 9 == 0):  # reconciliation gap
                mar.append((ym, [iso(y, m, d), no, region, p[0], net, cogs]))
            key = f"{ym}|{region}"
            rev_by_rm[key] = rev_by_rm.get(key, 0.0) + net

    # DQ: 24 exact duplicate rows (JS picks from the array including its header row)
    for _ in range(24):
        js_len = len(rev) + 1  # + header
        idx = 1 + math.floor(r() * (js_len - 2))
        src_ym, src_row = rev[idx - 1]
        rev.append((src_ym, list(src_row)))

    ops_h = ["month", "region", "warehouse", "orders_received", "orders_shipped", "shipped_on_time", "returns", "headcount"]
    ops: List[Tuple[str, Row]] = []
    for mi, (y, m) in enumerate(month_list):
        ym = f"{y}-{m:02d}"
        for ri, reg in enumerate(REGIONS):
            for w in (1, 2):
                base = js_round((600 - ri * 110) * season(m) * (1 + mi * 0.006) * (0.6 if w == 1 else 0.4))
                shipped = js_round(base * (0.95 + r() * 0.04))
                ot_rate = 0.93 + r() * 0.04
                if y == 2026 and m >= 8 and reg == "North America":
                    ot_rate -= 0.11  # scenario: NA on-time dip
                wh = f"{reg.split(' ')[0].upper()}-WH{w}"
                on_time = js_round(shipped * ot_rate)
                returns = js_round(shipped * (0.01 + r() * 0.015))
                headcount = js_round(14 + base / 40 + r() * 3)
                ops.append((ym, [iso(y, m, 1), reg, wh, base, shipped, on_time, returns, headcount]))

    exp_h = ["posting_date", "region", "department", "category", "supplier", "amount"]
    exp: List[Tuple[str, Row]] = []
    exp_by_rm: Dict[str, float] = {}
    for mi, (y, m) in enumerate(month_list):
        ym = f"{y}-{m:02d}"
        for ri, reg in enumerate(REGIONS):
            for dept, cats in DEPTS:
                for cat in cats:
                    n = 2 + math.floor(r() * 3)
                    for _ in range(n):
                        amt = (9000 if cat == "Salaries" else 1800) * (1 - ri * 0.18) * (0.7 + r() * 0.6) * (1 + mi * 0.004)
                        if y == 2026 and m >= 8 and reg == "APAC" and cat == "Freight":
                            amt *= 2.3  # scenario: APAC freight overrun
                        amt = r2(amt)
                        day = 1 + math.floor(r() * 27)
                        supplier = f"SUP-{100 + math.floor(r() * 60)}"
                        exp.append((ym, [iso(y, m, day), reg, dept, cat, supplier, amt]))
                        key = f"{ym}|{reg}"
                        exp_by_rm[key] = exp_by_rm.get(key, 0.0) + amt

    bud_h = ["month", "region", "line", "amount"]
    bud: List[Tuple[str, Row]] = []
    for y, m in month_list:
        if not ((y == 2025 and m >= 7) or y == 2026):
            continue
        ym = f"{y}-{m:02d}"
        for reg in REGIONS:
            ly = f"{y - 1}-{m:02d}|{reg}"
            rev_b = js_round((rev_by_rm.get(ly, 0.0) * 1.08) / 100) * 100
            opx_b = js_round((exp_by_rm.get(ly, 0.0) * 1.04) / 100) * 100
            bud.append((ym, [iso(y, m, 1), reg, "Revenue", rev_b]))
            bud.append((ym, [iso(y, m, 1), reg, "COGS", js_round(rev_b * 0.585 / 100) * 100]))
            bud.append((ym, [iso(y, m, 1), reg, "Opex", opx_b]))

    return {
        "revenue_invoices.csv": {"header": rev_h, "rows": rev},
        "margin_report.csv": {"header": mar_h, "rows": mar},
        "operations_monthly.csv": {"header": ops_h, "rows": ops},
        "expenses_ledger.csv": {"header": exp_h, "rows": exp},
        "budget_fy.csv": {"header": bud_h, "rows": bud},
    }


def to_csv(header: Sequence[str], rows: Sequence[Row]) -> str:
    """CSV text matching the alpha: quote only values containing a quote, comma or newline."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow(header)
    for row in rows:
        w.writerow([js_str(v) for v in row])
    return buf.getvalue()


def write_files(out_dir: Path, through: Optional[str] = None, month: Optional[str] = None,
                seed: int = SEED) -> Dict[str, int]:
    """Write source reports to out_dir.

    * through="YYYY-MM": every row up to and including that month (the backfill).
      The budget file is written in full: budgets are set before the year starts.
    * month="YYYY-MM": only that month's rows (a "new month drop"); no budget file.
    * neither: everything.
    Returns {file_name: rows_written}.
    """
    if through and month:
        raise ValueError("Use either through or month, not both.")
    data = build_source_reports(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: Dict[str, int] = {}
    for name, spec in data.items():
        rows = spec["rows"]
        if name == "budget_fy.csv":
            if month:
                continue
            keep = [row for _, row in rows]
        elif through:
            keep = [row for ym, row in rows if ym <= through]
        elif month:
            keep = [row for ym, row in rows if ym == month]
        else:
            keep = [row for _, row in rows]
        (out_dir / name).write_text(to_csv(spec["header"], keep), encoding="utf-8")
        written[name] = len(keep)
    return written


def main(argv: Optional[Sequence[str]] = None) -> None:
    ap = argparse.ArgumentParser(description="Generate synthetic monthly source reports.")
    ap.add_argument("--out", type=Path, required=True, help="Output folder")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--through", help="Backfill every month up to YYYY-MM (inclusive)")
    g.add_argument("--month", help="Only this month YYYY-MM (a new monthly drop)")
    ap.add_argument("--seed", type=int, default=SEED)
    a = ap.parse_args(argv)
    written = write_files(a.out, a.through, a.month, a.seed)
    for name, n in written.items():
        print(f"{name:<24} {n:>6} rows   owner: {OWNERS[name]}")


if __name__ == "__main__":
    main()
