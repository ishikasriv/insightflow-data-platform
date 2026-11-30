"""Turn period phrases into exact month ranges, using the fiscal calendar (FY starts in July).

Accepted (case-insensitive):
  2026-08                  one month
  2026-07..2026-09         a range of months (inclusive)
  Q1 FY27                  a fiscal quarter (Q1 FY27 = Jul-Sep 2026)
  FY26                     a fiscal year (FY26 = Jul 2025 - Jun 2026)
  latest | latest_month    the reporting month (latest month of actuals)
  current_quarter          the fiscal quarter containing the reporting month (to the reporting month)
  last_quarter             the full fiscal quarter before that
  fytd                     fiscal year to date (FY start to the reporting month)
  last_12_months           the 12 months ending with the reporting month
The resolved start/end and a label are always returned, so a receipt never says "last quarter"
without the dates.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

FY_START = 7
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


@dataclass(frozen=True)
class Period:
    start: str       # YYYY-MM
    end: str         # YYYY-MM
    label: str

    @property
    def months(self) -> int:
        return months_between(self.start, self.end)

    def shift(self, months: int) -> Period:
        s, e = add_months(self.start, months), add_months(self.end, months)
        return Period(s, e, range_label(s, e))


def add_months(ym: str, k: int) -> str:
    y, m = map(int, ym.split("-"))
    idx = y * 12 + (m - 1) + k
    return f"{idx // 12}-{idx % 12 + 1:02d}"


def months_between(a: str, b: str) -> int:
    ya, ma = map(int, a.split("-"))
    yb, mb = map(int, b.split("-"))
    return (yb - ya) * 12 + (mb - ma) + 1


def fiscal(ym: str, fy_start: int = FY_START) -> tuple[int, int, str]:
    """(fiscal year number, fiscal quarter 1-4, first month of that quarter) for a month."""
    y, m = map(int, ym.split("-"))
    # A fiscal year is named after the calendar year it ends in (FY27 = Jul 2026 - Jun 2027).
    fy = y + 1 if (fy_start != 1 and m >= fy_start) else y
    idx = (m - fy_start) % 12
    q = idx // 3 + 1
    fy_first = f"{fy - 1}-{fy_start:02d}" if fy_start != 1 else f"{fy}-01"
    return fy, q, add_months(fy_first, (q - 1) * 3)


def month_label(ym: str) -> str:
    y, m = ym.split("-")
    return f"{MON[int(m) - 1]} {y}"


def range_label(start: str, end: str, fy_start: int = FY_START) -> str:
    if start == end:
        return month_label(start)
    fy, q, q_first = fiscal(start, fy_start)
    if start == q_first and end == add_months(q_first, 2):
        return f"Q{q} FY{fy % 100:02d} ({MON[int(start[5:]) - 1]}–{month_label(end)})"
    fy_first = add_months(q_first, -(q - 1) * 3)
    if start == fy_first and end == add_months(fy_first, 11):
        return f"FY{fy % 100:02d} ({month_label(start)}–{month_label(end)})"
    if start == fy_first:
        return f"FY{fy % 100:02d} to date ({month_label(start)}–{month_label(end)})"
    return f"{month_label(start)} – {month_label(end)}"


def _p(start: str, end: str) -> Period:
    if start > end:
        raise ValueError(f"Period starts after it ends: {start}..{end}")
    return Period(start, end, range_label(start, end))


def resolve(text: str, reporting_month: str, fy_start: int = FY_START) -> Period:
    t = text.strip().lower().replace(" ", "_")
    if re.fullmatch(r"\d{4}-\d{2}", t):
        return _p(t, t)
    m = re.fullmatch(r"(\d{4}-\d{2})\.\.(\d{4}-\d{2})", t)
    if m:
        return _p(m.group(1), m.group(2))
    m = re.fullmatch(r"q([1-4])_?fy(\d{2})", t)
    if m:
        q, fy = int(m.group(1)), 2000 + int(m.group(2))
        first = add_months(f"{fy - 1}-{fy_start:02d}", (q - 1) * 3)
        return _p(first, add_months(first, 2))
    m = re.fullmatch(r"fy(\d{2})", t)
    if m:
        fy = 2000 + int(m.group(1))
        first = f"{fy - 1}-{fy_start:02d}"
        return _p(first, add_months(first, 11))
    _, q, q_first = fiscal(reporting_month, fy_start)
    if t in ("latest", "latest_month", "this_month"):
        return _p(reporting_month, reporting_month)
    if t in ("current_quarter", "this_quarter", "qtd"):
        return _p(q_first, reporting_month)
    if t in ("last_quarter", "previous_quarter"):
        prev = add_months(q_first, -3)
        return _p(prev, add_months(prev, 2))
    if t in ("fytd", "ytd"):
        return _p(add_months(q_first, -(q - 1) * 3), reporting_month)
    if t in ("last_12_months", "ltm", "ttm"):
        return _p(add_months(reporting_month, -11), reporting_month)
    raise ValueError(f"Unrecognised period '{text}'. Try 2026-08, 2026-07..2026-09, Q1 FY27, FY26, fytd, "
                     "latest, current_quarter, last_quarter or last_12_months.")
