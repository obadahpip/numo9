"""Payroll register (N-05-T06) in the K-01 report engine.

``payroll_register`` (``/o/<org>/reports/payroll-register``): one **row per employee**, one
**column per pay item** present in the selection, **totals**, grouped **by department**.

Parameters:

- ``run`` — a pay run (public id or number ``2026-25``): its lines; the header shows its pay date;
- else ``date_from`` / ``date_to`` — the runs whose **pay date** is in the range (required when
  no run is given);
- ``department`` — a department code (only its employees); ``group_by`` — ``department``
  (default: a section and a subtotal row per department, "No department" last) or ``none``.

Only runs that have their payroll journal count (posted, paid — and a voided run together with its
reversal run, which negates it): the register is the posted payroll, the figures the tie-out
(N-05-T07) compares with the journal. Every figure is the pay-run lines' items — the same rows the
stubs show (N-05-T02), never recalculated.

Columns: ``hours``, then the items by kind — earnings, taxable benefits, reimbursements,
statutory deductions (CPP, CPP2, QPP, QPP2, EI, QPIP, income tax…), other deductions, employer
contributions — keyed ``<kind>:<code>`` and labelled like the stub; then ``gross``,
``deductions`` (employee), ``net`` and ``employer``. An employee paid by several runs in the range
has one row with the sums.

Each employee row's ``drill`` names the worker and the lines behind it (run, line, journal) — the
register screen (N-05-T09) opens the run line and the journal from it. Data validation: Σ rows =
the subtotal = Σ lines of the department; the grand total = Σ lines of the selection.

Gated by ``payroll.core.read``; the person needs ``payroll.runs.view``.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, cast

from django.db import models
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.reports.engine import (
    Column,
    ParamSpec,
    ReportDefinition,
    ReportError,
    ReportRow,
    register,
)

from .models import PayItemKind, PayRun, PayRunItem, PayRunLine
from .stub_data import CODE_LABELS, EMPLOYER_ORDER, STATUTORY_ORDER

ZERO = Decimal("0.00")
GROUPS = ("department", "none")
#: Item kinds in column order.
KIND_ORDER: tuple[str, ...] = (
    PayItemKind.EARNING,
    PayItemKind.BENEFIT,
    PayItemKind.REIMBURSEMENT,
    PayItemKind.STATUTORY,
    PayItemKind.DEDUCTION,
    PayItemKind.EMPLOYER,
)
SUMMARY = ("gross", "deductions", "net", "employer")
NO_DEPARTMENT = "-"


@dataclass
class RegisterRow(ReportRow):
    """A register row that keeps the lines behind it (its drill)."""

    lines: list[int] = field(default_factory=list)


def find_run(value: str) -> PayRun:
    """The run named by public id or number (active organisation)."""
    text = (value or "").strip()
    rows = PayRun.objects.filter(deleted_at__isnull=True)
    found: PayRun | None
    try:
        found = rows.filter(public_id=uuid.UUID(text)).first()
    except ValueError:
        year, _sep, sequence = text.partition("-")
        found = (
            rows.filter(year=int(year), sequence=int(sequence)).first()
            if year.isdigit() and sequence.isdigit()
            else None
        )
    if found is None:
        raise ReportError(f"There's no pay run {text!r}.", code="payroll.register.run")
    return cast(PayRun, found)


def selection(organisation: Any, params: dict[str, Any]) -> models.QuerySet[PayRunLine]:
    """The lines the register shows (module docstring)."""
    rows = PayRunLine.objects.filter(
        organisation_id=organisation.pk,
        run__deleted_at__isnull=True,
        run__journal__isnull=False,
    )
    if params.get("run"):
        rows = rows.filter(run=find_run(str(params["run"])))
    else:
        start, end = params.get("date_from"), params.get("date_to")
        if start is None or end is None:
            raise ReportError(
                "Give a pay run or a range of pay dates.", code="reports.param.required"
            )
        if end < start:
            raise ReportError("date_to is before date_from.", code="reports.param.invalid")
        rows = rows.filter(run__pay_date__gte=start, run__pay_date__lte=end)
    if params.get("department"):
        rows = rows.filter(department__code__iexact=str(params["department"]).strip())
    return rows


def _order(kind: str, code: str) -> tuple[int, int, str]:
    position = KIND_ORDER.index(kind) if kind in KIND_ORDER else len(KIND_ORDER)
    if kind == PayItemKind.STATUTORY and code in STATUTORY_ORDER:
        return (position, STATUTORY_ORDER.index(code), code)
    if kind == PayItemKind.EMPLOYER and code in EMPLOYER_ORDER:
        return (position, EMPLOYER_ORDER.index(code), code)
    if kind == PayItemKind.EARNING and code in ("salary", "hourly"):
        return (position, 0, code)
    return (position, 50, code)


def _label(code: str, type_name: str | None) -> str:
    if type_name:
        return type_name
    if code == "provincial_tax":
        return _("Provincial income tax")
    if code in CODE_LABELS:
        return str(CODE_LABELS[code])
    return code


def item_columns(lines: models.QuerySet[PayRunLine]) -> list[tuple[str, str]]:
    """``(key, label)`` of the item columns of ``lines``, in column order."""
    from .item_seed import display_name
    from .models import PayItemType

    found = (
        PayRunItem.objects.filter(line__in=lines)
        .values_list("kind", "code", "item_type_id")
        .distinct()
    )
    types = {
        row.pk: row
        for row in PayItemType._base_manager.filter(
            pk__in={item_type for _k, _c, item_type in found if item_type}
        )
    }
    columns: dict[str, tuple[tuple[int, int, str], str]] = {}
    for kind, code, item_type in found:
        key = f"{kind}:{code}"
        type_row = types.get(item_type) if item_type else None
        label = _label(code, display_name(type_row) if type_row is not None else None)
        if key not in columns or (type_row is not None and columns[key][1] == code):
            columns[key] = (_order(kind, code), label)
    return [(key, label) for key, (_o, label) in sorted(columns.items(), key=lambda i: i[1][0])]


@register
class PayrollRegisterReport(ReportDefinition):
    id = "payroll_register"
    slug = "payroll-register"
    name = gettext_lazy("Payroll register")
    description = gettext_lazy(
        "Every employee's earnings, deductions, net pay and employer contributions for a pay run "
        "or a range of pay dates, by department, with totals that equal the posted payroll "
        "journal."
    )
    category = "payroll"
    feature = "payroll.core.read"
    permission = "payroll.runs.view"
    book_specific = False
    keywords = (
        gettext_lazy("payroll register"),
        gettext_lazy("pay run"),
        gettext_lazy("payroll journal"),
        "registre de paie",
    )
    params = (
        ParamSpec("run", "text"),
        ParamSpec("date_from", "date"),
        ParamSpec("date_to", "date"),
        ParamSpec("department", "text"),
        ParamSpec("group_by", "choice", "department", GROUPS),
    )

    def clean_params(self, raw: Any) -> dict[str, Any]:
        params = super().clean_params(raw)
        if params.get("run"):
            from numo9.tenancy.context import current_org, org_context

            organisation = current_org()
            if organisation is not None:
                with org_context(organisation):
                    run = find_run(str(params["run"]))
                params["date_from"] = params["date_to"] = run.pay_date  # the header's period
        return params

    def columns(self, params: dict[str, Any]) -> list[Column]:
        from numo9.tenancy.context import current_org

        organisation = current_org()
        items = item_columns(selection(organisation, params)) if organisation is not None else []
        return [
            Column("hours", _("Hours")),
            *(Column(key, label) for key, label in items),
            Column("gross", _("Gross pay")),
            Column("deductions", _("Employee deductions")),
            Column("net", _("Net pay")),
            Column("employer", _("Employer contributions")),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        lines = selection(organisation, params)
        keys = [column.key for column in self.columns(params)]
        line_rows = list(
            lines.select_related("worker", "department", "run", "run__journal").order_by(
                "worker__legal_last_name", "worker__legal_first_name", "worker_id", "run_id"
            )
        )
        sums: dict[int, dict[str, Decimal]] = defaultdict(dict)
        for line_id, kind, code, amount in PayRunItem.objects.filter(line__in=lines).values_list(
            "line_id", "kind", "code", "amount"
        ):
            key = f"{kind}:{code}"
            sums[line_id][key] = sums[line_id].get(key, ZERO) + Decimal(amount)
        return {"keys": keys, "lines": line_rows, "items": sums}

    def _values(self, keys: list[str], lines: list[PayRunLine], items: dict[int, Any]) -> list[Any]:
        values: dict[str, Decimal] = dict.fromkeys(keys, ZERO)
        for line in lines:
            values["hours"] += Decimal(line.hours)
            values["gross"] += Decimal(line.gross)
            values["deductions"] += Decimal(line.employee_deductions)
            values["net"] += Decimal(line.net)
            values["employer"] += Decimal(line.employer_contributions)
            for key, amount in items.get(line.pk, {}).items():
                values[key] = values.get(key, ZERO) + amount
        return [values[key] for key in keys]

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        keys, items = data["keys"], data["items"]
        by_worker: dict[int, list[PayRunLine]] = defaultdict(list)
        for line in data["lines"]:
            by_worker[line.worker_id].append(line)
        groups: dict[str, list[list[PayRunLine]]] = defaultdict(list)
        names: dict[str, str] = {}
        for worker_lines in by_worker.values():
            department = worker_lines[-1].department
            key = department.code if department is not None else NO_DEPARTMENT
            names[key] = (
                f"{department.name} ({department.code})"
                if department is not None
                else _("No department")
            )
            groups[key].append(worker_lines)
        grouped = (params.get("group_by") or "department") == "department"
        out: list[ReportRow] = []
        order = sorted(groups, key=lambda k: (k == NO_DEPARTMENT, names[k].lower()))
        for key in order if grouped else ["*"]:
            members = groups[key] if grouped else [m for k in order for m in groups[k]]
            if grouped:
                out.append(ReportRow(key=f"department:{key}", label=names[key], kind="section"))
            for worker_lines in sorted(members, key=lambda ls: _sort_name(ls[0])):
                out.append(self._employee_row(keys, worker_lines, items, level=1 if grouped else 0))
            if grouped:
                every = [line for worker_lines in members for line in worker_lines]
                out.append(
                    RegisterRow(
                        key=f"subtotal:{key}",
                        label=_("Total %(department)s") % {"department": names[key]},
                        kind="total",
                        level=1,
                        values=self._values(keys, every, items),
                        lines=[line.pk for line in every],
                    )
                )
        return out

    def _employee_row(
        self, keys: list[str], lines: list[PayRunLine], items: dict[int, Any], *, level: int
    ) -> RegisterRow:
        worker = lines[0].worker
        return RegisterRow(
            key=f"worker:{worker.public_id}",
            label=str(worker.display_name),
            kind="row",
            level=level,
            values=self._values(keys, lines, items),
            drill={
                "kind": "payroll_lines",
                "worker": str(worker.public_id),
                "employee_number": worker.employee_number or "",
                "lines": [
                    {
                        "line": line.pk,
                        "run": str(line.run.public_id),
                        "run_number": line.run.number,
                        "pay_date": line.run.pay_date.isoformat(),
                        "journal": (
                            str(line.run.journal.public_id)
                            if line.run.journal is not None
                            else None
                        ),
                        "journal_number": (
                            line.run.journal.number if line.run.journal is not None else None
                        ),
                    }
                    for line in lines
                ],
            },
            lines=[line.pk for line in lines],
        )

    def alerts(self, organisation: Any, result: Any) -> list[dict[str, Any]]:
        """The latest failed tie-out (N-05-T07) of a run in the selection: a red alert."""
        from numo9.documents.formatting import format_money

        from .tieout import failed_checks

        run_ids = list(
            selection(organisation, result.params).values_list("run_id", flat=True).distinct()
        )
        found: list[dict[str, Any]] = []
        for check in failed_checks(run_ids):
            accounts = [row for row in check.rows if Decimal(row["difference"])]
            found.append(
                {
                    "code": "payroll.register.tieout_failed",
                    "level": "error",
                    "message": _(
                        "%(run)s doesn't tie to its payroll journal: %(accounts)s. Fix before "
                        "continuing."
                    )
                    % {
                        "run": str(check.run),
                        "accounts": "; ".join(
                            _("%(code)s register %(register)s, journal %(journal)s")
                            % {
                                "code": row["code"],
                                "register": format_money(row["register"]),
                                "journal": format_money(row["journal"]),
                            }
                            for row in accounts
                        ),
                    },
                    "detail": {"run": str(check.run.public_id), "accounts": accounts},
                }
            )
        return found

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        employees = [row for row in rows if row.kind == "row"]
        if not employees:
            return []
        width = len(employees[0].values)
        values: list[Decimal | None] = [
            sum((row.values[i] or ZERO for row in employees), ZERO) for i in range(width)
        ]
        return [
            ReportRow(
                key="total",
                label=_("Total — %(count)s employees") % {"count": len(employees)},
                kind="total",
                values=values,
            )
        ]


def _journal(line: PayRunLine, what: str) -> str | None:
    entry = line.run.journal
    if entry is None:
        return None
    return str(entry.public_id) if what == "id" else str(entry.number)


def _sort_name(line: PayRunLine) -> tuple[str, str]:
    worker = line.worker
    return (worker.legal_last_name.lower(), worker.legal_first_name.lower())


__all__ = ["PayrollRegisterReport", "RegisterRow", "find_run", "item_columns", "selection"]
