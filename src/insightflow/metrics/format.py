"""Number formatting for metric values and changes (UK conventions, £ by default).

A change that rounds to zero is shown as "±0.0" and treated as neutral (no good/bad), so a
tiny negative never shows up red with a down arrow. Percent metrics change in percentage
points (pp), not percent.
"""
from __future__ import annotations

CURRENCY = "£"


def _num(v) -> float | None:
    return None if v is None else float(v)


def format_value(v, fmt: str, currency: str = CURRENCY) -> str:
    x = _num(v)
    if x is None:
        return "n/a"
    if fmt == "percent":
        return f"{x * 100:.1f}%"
    if fmt == "currency":
        sign = "-" if x < 0 else ""
        return f"{sign}{currency}{abs(x):,.2f}"
    return f"{x:,.0f}" if float(x).is_integer() else f"{x:,.2f}"


def format_change(variance, variance_pct, fmt: str, currency: str = CURRENCY) -> tuple[str, bool]:
    """(text, is_flat). Percent metrics: '+2.1 pp'. Others: '+£12,345.00 (+3.0%)'."""
    v, pct = _num(variance), _num(variance_pct)
    if v is None:
        return "n/a", True
    if fmt == "percent":
        pp = v * 100
        flat = abs(pp) < 0.05
        return f"{'±' if flat else '+' if pp > 0 else '−'}{abs(pp):.1f} pp", flat
    flat = abs(pct * 100) < 0.05 if pct is not None else v == 0
    sign = "±" if flat else "+" if v > 0 else "−"
    body = f"{currency}{abs(v):,.2f}" if fmt == "currency" else (f"{abs(v):,.0f}" if float(v).is_integer()
                                                                  else f"{abs(v):,.2f}")
    return f"{sign}{body}" + (f" ({sign}{abs(pct) * 100:.1f}%)" if pct is not None else ""), flat


def is_good(variance, direction: str) -> bool | None:
    v = _num(variance)
    if v is None or v == 0:
        return None
    return v > 0 if direction == "up" else v < 0
