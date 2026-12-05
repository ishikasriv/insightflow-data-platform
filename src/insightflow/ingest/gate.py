"""Pre-load gate: decides whether a file may enter bronze at all.

Bronze accepts data exactly as received, so problems *inside* the data (odd dates,
currency text, duplicates) are allowed through and handled in silver. The gate only
blocks files that are the wrong shape for their report, where loading would be meaningless:

BLOCK  (file is rejected, nothing is loaded)
  * EMPTY_FILE               no header or no data rows
  * UNKNOWN_SOURCE           file name doesn't match a known source report
  * MISSING_COLUMNS          a required column is absent
  * SUMMARISED_REPORT        3+ month-name headers: a pivoted/summary report, not row-level (alpha rule)
  * NO_DATE_COLUMN           the date column doesn't parse as dates (>= 90%)
  * NON_NUMERIC_COLUMN       a required numeric column doesn't parse as numbers (>= 95%)
  * COLUMN_ALMOST_EMPTY      a required column is more than 90% empty
WARN   (loaded, but flagged)
  * COLUMN_MOSTLY_EMPTY      a required column is more than 20% empty
  * EXTRA_COLUMNS            columns the spec doesn't know (kept in bronze, ignored downstream)
  * MIXED_DATE_FORMATS       the date column mixes ISO and DD/MM/YYYY
  * AMBIGUOUS_SLASH_DATES    DD/MM vs MM/DD can't be told apart; read as UK DD/MM
  * CURRENCY_TEXT_NUMBERS    numbers stored as text like "£1,234.50"
  * DUPLICATE_ROWS           exact duplicate rows (removed in silver)
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field

from insightflow.ingest.source_specs import BY_FILE, SourceSpec
from insightflow.profiling.profiler import RE_SLASH, classify, profile_column

MONTH_NAMES = re.compile(
    r"^(jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s\-_']*(\d{2,4})?$", re.IGNORECASE)
ALMOST_EMPTY = 0.90
MOSTLY_EMPTY = 0.20


@dataclass
class Finding:
    code: str
    severity: str                  # block | warn | info
    message: str
    column: str | None = None
    count: int | None = None


@dataclass
class GateResult:
    file_name: str
    source: str | None
    status: str                    # pass | warn | block
    rows: int
    period_min: str | None = None
    period_max: str | None = None
    findings: list[Finding] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def check(file_name: str, header: Sequence[str], rows: Sequence[Sequence[str | None]],
          spec: SourceSpec | None = None) -> GateResult:
    spec = spec or BY_FILE.get(file_name)
    header = [h.strip() for h in header]
    f: list[Finding] = []
    res = GateResult(file_name=file_name, source=spec.source if spec else None, status="pass", rows=len(rows))

    if not header or not rows:
        f.append(Finding("EMPTY_FILE", "block", f"{file_name} has no {'header' if not header else 'data rows'}."))
        return _finish(res, f)
    if spec is None:
        f.append(Finding("UNKNOWN_SOURCE", "block",
                         f"{file_name} isn't a known source report. Expected one of: {', '.join(sorted(BY_FILE))}."))
        return _finish(res, f)

    month_headers = [h for h in header if MONTH_NAMES.match(h)]
    if len(month_headers) >= 3:
        f.append(Finding("SUMMARISED_REPORT", "block",
                         f"{len(month_headers)} columns are months ({', '.join(month_headers[:4])}…). "
                         "This looks like a summarised report; send the row-level export instead.",
                         count=len(month_headers)))

    missing = [c for c in spec.required if c not in header]
    if missing:
        f.append(Finding("MISSING_COLUMNS", "block", f"Required column(s) missing: {', '.join(missing)}.",
                         count=len(missing)))
    extra = [c for c in header if c not in spec.required]
    if extra:
        f.append(Finding("EXTRA_COLUMNS", "warn",
                         f"Unexpected column(s) kept in bronze but ignored downstream: {', '.join(extra)}.",
                         count=len(extra)))
    if missing:
        return _finish(res, f)

    idx = {h: i for i, h in enumerate(header)}
    col = lambda name: [r[idx[name]] if idx[name] < len(r) else None for r in rows]

    for name in spec.required:
        p = profile_column(name, idx[name] + 1, col(name))
        if p.null_pct > ALMOST_EMPTY:
            f.append(Finding("COLUMN_ALMOST_EMPTY", "block", f"{name} is {p.null_pct:.0%} empty.", name, p.null_count))
        elif p.null_pct > MOSTLY_EMPTY:
            f.append(Finding("COLUMN_MOSTLY_EMPTY", "warn", f"{name} is {p.null_pct:.0%} empty.", name, p.null_count))
        if name == spec.date_column:
            if p.inferred_type != "date":
                f.append(Finding("NO_DATE_COLUMN", "block",
                                 f"{name} should be a date column but only some values read as dates.", name))
            else:
                res.period_min, res.period_max = (p.min_value or "")[:7] or None, (p.max_value or "")[:7] or None
                dmy = p.pattern_counts.get("dd/mm/yyyy", 0)
                if dmy and p.pattern_counts.get("iso_date", 0):
                    f.append(Finding("MIXED_DATE_FORMATS", "warn",
                                     f"{name} mixes YYYY-MM-DD and DD/MM/YYYY; {dmy} values are DD/MM/YYYY "
                                     "and will be converted in silver.", name, dmy))
                amb = sum(1 for v in col(name) if _ambiguous(v))
                if amb:
                    f.append(Finding("AMBIGUOUS_SLASH_DATES", "warn",
                                     f"{amb} slash dates could be day/month or month/day; read as UK day/month.",
                                     name, amb))
        if name in spec.numeric:
            if p.inferred_type != "number":
                f.append(Finding("NON_NUMERIC_COLUMN", "block",
                                 f"{name} should be numeric but fewer than 95% of values are numbers.", name))
            cur = p.pattern_counts.get("currency_text", 0)
            if cur:
                f.append(Finding("CURRENCY_TEXT_NUMBERS", "warn",
                                 f"{cur} values in {name} are currency text (e.g. \"£1,234.50\") and will be "
                                 "converted to numbers in silver.", name, cur))

    dup = sum(c - 1 for c in Counter(tuple(r) for r in rows).values() if c > 1)
    if dup:
        f.append(Finding("DUPLICATE_ROWS", "warn", f"{dup} rows are exact duplicates; they'll be removed in silver.",
                         count=dup))
    return _finish(res, f)


def _ambiguous(v: str | None) -> bool:
    m = RE_SLASH.match((v or "").strip())
    return bool(m) and int(m.group(1)) <= 12 and int(m.group(2)) <= 12 and m.group(1) != m.group(2)


def _finish(res: GateResult, f: list[Finding]) -> GateResult:
    res.findings = f
    res.status = "block" if any(x.severity == "block" for x in f) else "warn" if any(
        x.severity == "warn" for x in f) else "pass"
    return res


__all__ = ["Finding", "GateResult", "check", "classify"]
