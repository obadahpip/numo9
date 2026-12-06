"""What the review step of the pay-run wizard reads (N-04-T25/T26, N-02-T17) — all from what the
calculation stored, never recomputed.

- ``maxima(trace)`` — the year-to-date maxima a line reached on its run (CPP, CPP2, QPP, QPP2, EI,
  QPIP): ``[{"code", "label", "year", "maximum", "deducted"}]``, for the "CPP maximum reached"
  badge and its sentence ("Maya Chen reached the 2026 CPP maximum (4,230.45) on this run. No CPP
  is deducted for the rest of 2026."). The maximum is the one the formula applied: the pension
  plans' ``max`` entry (pro-rated by pensionable months, T4127 *PM*), and for EI / QPIP the
  premiums year to date plus the room left (= the maximum premium). ``PayRunLine.trace`` holds the
  ``CalcResult.as_dict()`` of the line (ADR-0016).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

#: Maxima in the order they're shown, with their names (data codes, not translated here).
MAXIMA: tuple[tuple[str, str], ...] = (
    ("cpp", "CPP"),
    ("cpp2", "CPP2"),
    ("qpp", "QPP"),
    ("qpp2", "QPP2"),
    ("ei", "EI"),
    ("qpip", "QPIP"),
)

#: The year-to-date field of ``CalcInput.ytd`` of a premium whose maximum isn't traced as ``max``.
_YTD_FIELD = {"ei": "ei", "qpip": "qpip"}


def _decimal(raw: Any) -> Decimal | None:
    if raw is None or raw == "":
        return None
    try:
        return Decimal(str(raw))
    except InvalidOperation:
        return None


def _entries(trace: dict[str, Any], step: str) -> dict[str, Any]:
    """The last value of each variable of ``step`` in the stored trace."""
    found: dict[str, Any] = {}
    for entry in ((trace.get("trace") or {}).get("entries")) or []:
        if entry.get("step") == step:
            found[str(entry.get("variable"))] = entry.get("value")
    return found


def _maximum(trace: dict[str, Any], code: str) -> Decimal | None:
    values = _entries(trace, code)
    traced = _decimal(values.get("max"))
    if traced is not None:
        return traced
    room = _decimal(values.get("room"))
    field = _YTD_FIELD.get(code)
    if room is None or field is None:
        return None
    ytd = _decimal(((trace.get("inputs") or {}).get("ytd") or {}).get(field)) or Decimal(0)
    return ytd + room


def maxima(trace: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The maxima the line reached on this run (module docstring); ``[]`` before a calculation."""
    trace = trace or {}
    reached = set(((trace.get("contributions") or {}).get("maxima_reached")) or [])
    if not reached:
        return []
    pay_date = str((trace.get("inputs") or {}).get("pay_date") or "")
    year = int(pay_date[:4]) if pay_date[:4].isdigit() else None
    items = {
        str(code): str(amount)
        for kind, code, amount in trace.get("items") or []
        if kind == "statutory"
    }
    rows: list[dict[str, Any]] = []
    for code, label in MAXIMA:
        if code not in reached:
            continue
        maximum = _maximum(trace, code)
        rows.append(
            {
                "code": code,
                "label": label,
                "year": year,
                "maximum": None if maximum is None else f"{maximum:.2f}",
                "deducted": items.get(code, "0.00"),
            }
        )
    return rows


def line_statutory(trace: dict[str, Any] | None) -> dict[str, Any]:
    """The statutory summary of a line for the review grid (N-04-T26): ``status`` (``calculated``,
    ``not_calculated``, ``never_calculated``), the maxima reached and the warning codes."""
    trace = trace or {}
    return {
        "status": str(trace.get("status") or "never_calculated"),
        "maxima": maxima(trace),
        "warnings": list(trace.get("warnings") or []),
    }
