"""Column profiling for raw (bronze) data.

Bronze stores every value as text, exactly as received. The profiler describes what is
really in each column so problems are visible before anything is cleaned:
inferred type, missing %, distinct values, min/max, top values, and how many values
follow each pattern (ISO date, DD/MM/YYYY date, currency text, plain number, ...).

Rules follow the InsightFlow AI alpha (`engine.js` inferColumn):
  * a column is a DATE if at least 90% of non-empty values parse as a date
  * a column is a NUMBER if at least 95% of non-empty values parse as a number
    (currency text such as "£1,234.50" counts as a number, but is reported separately)
  * otherwise TEXT
Results are written to `ops.column_profiles` by the pipeline (M1/M2).
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import date

DATE_THRESHOLD = 0.90
NUMBER_THRESHOLD = 0.95

RE_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
RE_SLASH = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
RE_PLAIN_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")
RE_CURRENCY_TEXT = re.compile(r"^\(?-?[£$€]\s?-?[\d,]+(\.\d+)?\)?$|^-?[\d]{1,3}(,\d{3})+(\.\d+)?$")

PATTERNS = ["empty", "iso_date", "dd/mm/yyyy", "plain_number", "currency_text", "text"]


def _valid_date(y: int, m: int, d: int) -> bool:
    try:
        date(y, m, d)
        return True
    except ValueError:
        return False


def classify(value: str | None) -> str:
    """The pattern one raw value follows."""
    v = (value or "").strip()
    if v == "":
        return "empty"
    m = RE_ISO.match(v)
    if m and _valid_date(int(m.group(1)), int(m.group(2)), int(m.group(3))):
        return "iso_date"
    m = RE_SLASH.match(v)
    if m and _valid_date(int(m.group(3)), int(m.group(2)), int(m.group(1))):
        return "dd/mm/yyyy"  # UK convention, as in the alpha; ambiguity is reported by the gate
    if RE_PLAIN_NUMBER.match(v):
        return "plain_number"
    if RE_CURRENCY_TEXT.match(v):
        return "currency_text"
    return "text"


def parse_number(value: str) -> float | None:
    """Number from plain or currency-formatted text; None if not a number."""
    v = (value or "").strip()
    kind = classify(v)
    if kind == "plain_number":
        return float(v)
    if kind == "currency_text":
        neg = v.startswith("(") and v.endswith(")") or "-" in v
        digits = re.sub(r"[^\d.]", "", v)
        return -float(digits) if neg else float(digits)
    return None


@dataclass
class ColumnProfile:
    column: str
    position: int
    inferred_type: str               # date | number | text | empty
    rows: int
    null_count: int
    null_pct: float
    distinct_count: int
    min_value: str | None
    max_value: str | None
    top_values: list[list[object]] = field(default_factory=list)   # [[value, count], ...]
    pattern_counts: dict[str, int] = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def profile_column(name: str, position: int, values: Sequence[str | None], top_n: int = 5) -> ColumnProfile:
    n = len(values)
    patterns = Counter(classify(v) for v in values)
    nulls = patterns.get("empty", 0)
    filled = n - nulls
    dates = patterns.get("iso_date", 0) + patterns.get("dd/mm/yyyy", 0)
    numbers = patterns.get("plain_number", 0) + patterns.get("currency_text", 0)
    if filled == 0:
        kind = "empty"
    elif dates / filled >= DATE_THRESHOLD:
        kind = "date"
    elif numbers / filled >= NUMBER_THRESHOLD:
        kind = "number"
    else:
        kind = "text"

    non_empty = [(v or "").strip() for v in values if (v or "").strip() != ""]
    lo = hi = None
    if kind == "number":
        nums = [x for x in (parse_number(v) for v in non_empty) if x is not None]
        if nums:
            lo, hi = _fmt(min(nums)), _fmt(max(nums))
    elif kind == "date":
        isos = [_to_iso(v) for v in non_empty]
        isos = [d for d in isos if d]
        if isos:
            lo, hi = min(isos), max(isos)
    elif non_empty:
        lo, hi = min(non_empty), max(non_empty)

    counts = Counter(non_empty)
    return ColumnProfile(
        column=name, position=position, inferred_type=kind, rows=n, null_count=nulls,
        null_pct=round(nulls / n, 4) if n else 0.0, distinct_count=len(counts),
        min_value=lo, max_value=hi,
        top_values=[[v, c] for v, c in counts.most_common(top_n)],
        pattern_counts={p: patterns[p] for p in PATTERNS if patterns.get(p)},
    )


def profile_table(header: Sequence[str], rows: Sequence[Sequence[str | None]]) -> list[ColumnProfile]:
    out = []
    for i, name in enumerate(header):
        col = [r[i] if i < len(r) else None for r in rows]
        out.append(profile_column(name, i + 1, col))
    return out


def _to_iso(v: str) -> str | None:
    m = RE_ISO.match(v)
    if m:
        return v
    m = RE_SLASH.match(v)
    if m and _valid_date(int(m.group(3)), int(m.group(2)), int(m.group(1))):
        return f"{int(m.group(3)):04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    return None


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else f"{x:.2f}"
