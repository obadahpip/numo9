"""What the review step of the pay-run wizard reads (N-04-T25/T26, N-02-T17) — all from what the
calculation stored, never recomputed.

- ``maxima(trace)`` — the year-to-date maxima a line reached on its run (CPP, CPP2, QPP, QPP2, EI,
  QPIP): ``[{"code", "label", "year", "maximum", "deducted"}]``, for the "CPP maximum reached"
  badge and its sentence ("Maya Chen reached the 2026 CPP maximum (4,230.45) on this run. No CPP
  is deducted for the rest of 2026."). The maximum is the one the formula applied: the pension
  plans' ``max`` entry (pro-rated by pensionable months, T4127 *PM*), and for EI / QPIP the
  premiums year to date plus the room left (= the maximum premium). ``PayRunLine.trace`` holds the
  ``CalcResult.as_dict()`` of the line (ADR-0016).
- ``line_statutory(trace)`` — the per-line summary of the review grid: status, maxima, warnings.
- ``variance(run)`` — the variance panel (N-02-T17, ±15 % rule of Phase 3 §3 and wireframe
  n02-442 marker 1): the **last run** to compare with — the latest earlier regular run of the
  same schedule that is approved, posted or paid (a draft, a run waiting for approval and a
  voided run never count; an off-cycle run has no "last run") — its totals, and per line of this
  run the previous net and gross, the change in per cent and the flags: ``variance`` (net pay
  moved more than ``VARIANCE_THRESHOLD`` either way), ``new`` (not on the last run, or hired in
  this period), ``leaving`` (terminated on or before the period end: this is the final pay); and
  ``departed`` — employees of the last run who aren't on this one (``terminated`` with the date,
  or simply not on the run).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .models import PayRun, PayRunLine

#: Net pay moving more than this share either way since the last run is flagged.
VARIANCE_THRESHOLD = Decimal("0.15")
#: Statuses of a run that counts as "the last run".
COMPARABLE_STATUSES: tuple[str, ...] = ("approved", "posted", "paid")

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


def previous_run(run: PayRun) -> PayRun | None:
    """The last run to compare ``run`` with (module docstring), or None."""
    from .models import PayRun, PayRunType

    if run.schedule_id is None or run.run_type != PayRunType.REGULAR:
        return None
    found: PayRun | None = (
        PayRun.objects.filter(
            schedule_id=run.schedule_id,
            run_type=PayRunType.REGULAR,
            status__in=COMPARABLE_STATUSES,
            pay_date__lt=run.pay_date,
            deleted_at__isnull=True,
        )
        .exclude(pk=run.pk)
        .order_by("-pay_date", "-sequence")
        .first()
    )
    return found


def _money(value: Decimal) -> str:
    return f"{value:.2f}"


def change_percent(before: Decimal, after: Decimal) -> Decimal | None:
    """``(after − before) ÷ before`` in per cent to one decimal (half up); None when before is 0."""
    if before == 0:
        return None
    return ((after - before) * 100 / before).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def _flags(
    run: PayRun, line: PayRunLine, before: PayRunLine | None, has_previous: bool
) -> list[str]:
    worker = line.worker
    flags: list[str] = []
    hired_now = worker.hire_date is not None and worker.hire_date >= run.period_start
    if (has_previous and before is None) or hired_now:
        flags.append("new")
    if worker.termination_date is not None and worker.termination_date <= run.period_end:
        flags.append("leaving")
    if before is not None:
        if before.net == 0:
            moved = line.net != 0
        else:
            moved = abs(line.net - before.net) > abs(before.net) * VARIANCE_THRESHOLD
        if moved:
            flags.append("variance")
    return flags


def variance(run: PayRun) -> dict[str, Any]:
    """The variance panel of ``run`` (module docstring). Keys of ``lines`` are line public ids."""
    from .models import PayRunLine

    previous = previous_run(run)
    before: dict[int, PayRunLine] = {}
    if previous is not None:
        before = {
            row.worker_id: row
            for row in PayRunLine.objects.filter(run=previous).select_related("worker")
        }
    lines = PayRunLine.objects.filter(run=run).select_related("worker")
    on_run: set[int] = set()
    rows: dict[str, Any] = {}
    flagged = 0
    for line in lines:
        on_run.add(line.worker_id)
        earlier = before.get(line.worker_id)
        flags = _flags(run, line, earlier, previous is not None)
        flagged += bool(flags)
        net_change = None if earlier is None else change_percent(earlier.net, line.net)
        gross_change = None if earlier is None else change_percent(earlier.gross, line.gross)
        rows[str(line.public_id)] = {
            "previous": (
                None
                if earlier is None
                else {"gross": _money(earlier.gross), "net": _money(earlier.net)}
            ),
            "net_change": None if net_change is None else str(net_change),
            "gross_change": None if gross_change is None else str(gross_change),
            "flags": flags,
        }
    departed: list[dict[str, Any]] = []
    for worker_id, earlier in before.items():
        if worker_id in on_run:
            continue
        ended = earlier.worker.termination_date
        departed.append(
            {
                "worker": {
                    "id": str(earlier.worker.public_id),
                    "name": earlier.worker.display_name,
                },
                "previous_net": _money(earlier.net),
                "terminated": (
                    ended.isoformat() if ended is not None and ended <= run.period_end else None
                ),
            }
        )
    departed.sort(key=lambda row: str(row["worker"]["name"]))
    totals = None
    if previous is not None:
        totals = {
            "gross": _money(previous.gross),
            "employee_deductions": _money(previous.employee_deductions),
            "employer_contributions": _money(previous.employer_contributions),
            "net": _money(previous.net),
        }
    return {
        "threshold": str((VARIANCE_THRESHOLD * 100).normalize()),
        "previous": (
            None
            if previous is None
            else {
                "id": str(previous.public_id),
                "number": previous.number,
                "pay_date": previous.pay_date.isoformat(),
                "status": previous.status,
                "totals": totals,
                "net_change": _str(change_percent(previous.net, run.net)),
                "gross_change": _str(change_percent(previous.gross, run.gross)),
            }
        ),
        "lines": rows,
        "departed": departed,
        "flagged": flagged + len(departed),
    }


def _str(value: Decimal | None) -> str | None:
    return None if value is None else str(value)
