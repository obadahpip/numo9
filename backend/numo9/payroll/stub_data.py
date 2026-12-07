"""Pay stub data (N-05-T02): what a stub shows, assembled from the posted pay-run line.

``assemble(line)`` → ``StubData`` and ``assemble_run(run)`` → one ``StubData`` per line (YTD of
every worker read in one query). The PDF (N-05-T03), the payroll viewer, the register drill-down
and employee self-service (M-06) all read this one structure — a stub is **never recalculated**:

- **current** — the line's items, grouped by kind, code and item type (two items of one code in a
  line, such as two statutory holidays, make one row: amounts and hours added); ``gross``,
  ``deductions``, ``reimbursements``, ``benefits``, ``employer`` and ``net`` are the line's own
  figures, so the stub's net pay is the run line's net to the cent;
- **year to date** — per row and for the totals: the worker's lines with the same employer (the
  organisation) in the pay date's tax year, of runs posted or paid with a pay date up to this
  run's (a run on the same pay date counts when it was created before this one), **this run
  included** (also when it isn't posted yet: a preview). A voided run and its reversal run are
  both left out (they net to zero), like the N-04 YTD accumulator. A row with nothing this pay
  but an amount earlier in the year (a bonus in March) is still listed with 0.00 current;
- **sections** in a fixed order — earnings, taxable benefits (non-cash, not part of net pay),
  deductions (statutory first: CPP, CPP2, QPP, QPP2, EI, QPIP, then income tax — federal,
  provincial, Québec — then other deductions), reimbursements, employer contributions (optional:
  ``include_employer``); empty sections are left out;
- **employer** — legal (else display) name and mailing address from the organisation settings;
  **employee** — display name, employee number, department of the line (snapshot), mailing
  address, language; never the SIN. Labels and section titles are in the **employee's language**
  (the stub is the employee's document);
- **deposit** — the pay method and the account masked to its last four digits (``•••• 4521``,
  ``numo9.people.pii.bank_masked``); never the numbers;
- **vacation** — the balance after this pay (days, hours and the dollars banked when the policy
  carries them) of the worker's vacation policy from the M-03 leave ledger as of the pay date,
  and what this run accrued (the N-13 ``payrun:<id>`` entries).

``StubData.as_dict()`` is the JSON kept with each generated stub (``PayStub.data``, N-05-T04): the
version the employee sees stays the version that was issued.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import models
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from .models import (
    POSTED_STATUSES,
    PayItemKind,
    PayRun,
    PayRunItem,
    PayRunLine,
    PayRunType,
)

ZERO = Decimal("0.00")

#: Section key → the item kinds it lists (module docstring order).
SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("earnings", (PayItemKind.EARNING,)),
    ("benefits", (PayItemKind.BENEFIT,)),
    ("deductions", (PayItemKind.STATUTORY, PayItemKind.DEDUCTION)),
    ("reimbursements", (PayItemKind.REIMBURSEMENT,)),
    ("employer", (PayItemKind.EMPLOYER,)),
)

#: Statutory and employer codes in the order a stub lists them.
STATUTORY_ORDER: tuple[str, ...] = (
    "cpp",
    "cpp2",
    "qpp",
    "qpp2",
    "ei",
    "qpip",
    "income_tax",
    "federal_tax",
    "provincial_tax",
    "quebec_tax",
)
EMPLOYER_ORDER: tuple[str, ...] = tuple(f"{code}_employer" for code in STATUTORY_ORDER[:6])

#: Labels of the codes N-02 / N-04 / N-13 generate without an N-03 item type.
CODE_LABELS: dict[str, Any] = {
    "salary": gettext_lazy("Regular salary"),
    "hourly": gettext_lazy("Regular hours"),
    "overtime": gettext_lazy("Overtime"),
    "bonus": gettext_lazy("Bonus"),
    "vacation_pay": gettext_lazy("Vacation pay"),
    "group_term_life": gettext_lazy("Group term life insurance"),
    "cpp": gettext_lazy("CPP contributions"),
    "cpp2": gettext_lazy("Second CPP contributions (CPP2)"),
    "qpp": gettext_lazy("QPP contributions"),
    "qpp2": gettext_lazy("Second QPP contributions (QPP2)"),
    "ei": gettext_lazy("EI premiums"),
    "qpip": gettext_lazy("QPIP premiums"),
    "income_tax": gettext_lazy("Income tax"),
    "federal_tax": gettext_lazy("Federal income tax"),
    "quebec_tax": gettext_lazy("Québec income tax"),
    "cpp_employer": gettext_lazy("CPP (employer)"),
    "cpp2_employer": gettext_lazy("CPP2 (employer)"),
    "qpp_employer": gettext_lazy("QPP (employer)"),
    "qpp2_employer": gettext_lazy("QPP2 (employer)"),
    "ei_employer": gettext_lazy("EI (employer)"),
    "qpip_employer": gettext_lazy("QPIP (employer)"),
}


def section_titles() -> dict[str, str]:
    return {
        "earnings": _("Earnings"),
        "benefits": _("Taxable benefits (not paid in cash)"),
        "deductions": _("Deductions"),
        "reimbursements": _("Reimbursements"),
        "employer": _("Paid by your employer (not deducted)"),
    }


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


@dataclass
class StubRow:
    """One item of a section: this pay and the year to date."""

    key: str
    kind: str
    code: str
    label: str
    current: Decimal = ZERO
    ytd: Decimal = ZERO
    quantity: Decimal | None = None
    rate: Decimal | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "kind": self.kind,
            "code": self.code,
            "label": self.label,
            "current": _money(self.current),
            "ytd": _money(self.ytd),
            "quantity": None if self.quantity is None else f"{self.quantity:.2f}",
            "rate": None if self.rate is None else f"{self.rate.normalize():f}",
        }


@dataclass
class StubSection:
    key: str
    title: str
    rows: list[StubRow] = field(default_factory=list)

    @property
    def current(self) -> Decimal:
        return sum((row.current for row in self.rows), ZERO)

    @property
    def ytd(self) -> Decimal:
        return sum((row.ytd for row in self.rows), ZERO)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "rows": [row.as_dict() for row in self.rows],
            "current": _money(self.current),
            "ytd": _money(self.ytd),
        }


@dataclass(frozen=True)
class StubParty:
    name: str
    address: tuple[str, ...] = ()
    number: str = ""
    department: str = ""
    language: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "address": list(self.address),
            "number": self.number,
            "department": self.department,
            "language": self.language,
        }


@dataclass(frozen=True)
class StubVacation:
    """The vacation balance after this pay (M-03 ledger) and this run's accrual (N-13)."""

    policy: str
    days: Decimal
    hours: Decimal
    amount: Decimal | None
    accrued_amount: Decimal | None = None
    accrued_hours: Decimal | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "policy": self.policy,
            "days": f"{self.days.quantize(Decimal('0.01'))}",
            "hours": f"{self.hours:.2f}",
            "amount": _money(self.amount),
            "accrued_amount": _money(self.accrued_amount),
            "accrued_hours": None if self.accrued_hours is None else f"{self.accrued_hours:.2f}",
        }


@dataclass
class StubData:
    """Everything one stub shows (module docstring)."""

    run_id: str
    run_number: str
    run_type: str
    line_id: int
    worker_id: str
    period_start: dt.date
    period_end: dt.date
    pay_date: dt.date
    province: str
    employer: StubParty
    employee: StubParty
    sections: list[StubSection]
    gross: Decimal
    gross_ytd: Decimal
    deductions: Decimal
    deductions_ytd: Decimal
    reimbursements: Decimal
    benefits: Decimal
    employer_contributions: Decimal
    net: Decimal
    net_ytd: Decimal
    hours: Decimal
    pay_method: str
    deposit_account: str
    vacation: StubVacation | None = None

    def section(self, key: str) -> StubSection | None:
        return next((s for s in self.sections if s.key == key), None)

    def as_dict(self) -> dict[str, Any]:
        return {
            "run": {
                "id": self.run_id,
                "number": self.run_number,
                "run_type": self.run_type,
                "period_start": self.period_start.isoformat(),
                "period_end": self.period_end.isoformat(),
                "pay_date": self.pay_date.isoformat(),
            },
            "worker": self.worker_id,
            "province": self.province,
            "employer": self.employer.as_dict(),
            "employee": self.employee.as_dict(),
            "sections": [section.as_dict() for section in self.sections],
            "totals": {
                "gross": _money(self.gross),
                "gross_ytd": _money(self.gross_ytd),
                "deductions": _money(self.deductions),
                "deductions_ytd": _money(self.deductions_ytd),
                "reimbursements": _money(self.reimbursements),
                "benefits": _money(self.benefits),
                "employer_contributions": _money(self.employer_contributions),
                "net": _money(self.net),
                "net_ytd": _money(self.net_ytd),
                "hours": f"{self.hours:.2f}",
            },
            "deposit": {"method": self.pay_method, "account": self.deposit_account},
            "vacation": self.vacation.as_dict() if self.vacation is not None else None,
        }


# ---- year to date ------------------------------------------------------------------------------


def ytd_lines(
    run: PayRun, workers: Iterable[Any], *, same_day_all: bool = False
) -> models.QuerySet[PayRunLine]:
    """The lines whose amounts make up the YTD of ``workers`` on ``run``'s stubs (module
    docstring): posted / paid runs of the tax year up to the pay date, plus ``run`` itself.
    ``same_day_all`` (a re-issue, N-05-T10): every posted run of the pay date counts, also one
    created after ``run`` (the correction behind the re-issue)."""
    start = dt.date(run.pay_date.year, 1, 1)
    same_day = models.Q(run__pay_date=run.pay_date)
    if not same_day_all:
        same_day &= models.Q(run_id__lt=run.pk)
    earlier = (
        models.Q(run__status__in=sorted(POSTED_STATUSES))
        & models.Q(run__pay_date__gte=start)
        & (models.Q(run__pay_date__lt=run.pay_date) | same_day)
        & ~models.Q(run__run_type=PayRunType.REVERSAL)
    )
    return PayRunLine.objects.filter(
        organisation_id=run.organisation_id,
        worker__in=list(workers),
        run__deleted_at__isnull=True,
    ).filter(earlier | models.Q(run=run))


def _row_key(kind: str, code: str, item_type_id: int | None) -> str:
    return f"{kind}:{code}:{item_type_id or ''}"


def _ytd_by_worker(
    run: PayRun, workers: list[Any], *, same_day_all: bool = False
) -> tuple[dict[Any, dict[str, Any]], ...]:
    """Per worker id: ``{row key: (amount, kind, code, item type id)}`` and the net / gross sums."""
    lines = ytd_lines(run, workers, same_day_all=same_day_all)
    items: dict[Any, dict[str, Any]] = defaultdict(dict)
    for row in (
        PayRunItem.objects.filter(line__in=lines)
        .values("line__worker_id", "kind", "code", "item_type_id")
        .annotate(total=models.Sum("amount"))
    ):
        key = _row_key(row["kind"], row["code"], row["item_type_id"])
        items[row["line__worker_id"]][key] = (
            row["total"] or ZERO,
            row["kind"],
            row["code"],
            row["item_type_id"],
        )
    nets: dict[Any, dict[str, Any]] = {}
    for row in lines.values("worker_id").annotate(
        net=models.Sum("net"),
        gross=models.Sum("gross"),
        deductions=models.Sum("employee_deductions"),
    ):
        nets[row["worker_id"]] = dict(row)
    return items, nets


# ---- assembly -----------------------------------------------------------------------------------


def _label(kind: str, code: str, item_type: Any, description: str, province: str) -> str:
    if item_type is not None and item_type.name:
        from .item_seed import display_name

        return display_name(item_type)  # a system type's seeded name in the active language
    if code == "provincial_tax":
        return _("Provincial income tax (%(province)s)") % {"province": province or "—"}
    if code in CODE_LABELS:
        return str(CODE_LABELS[code])
    return description or code


def _order(kind: str, code: str) -> tuple[int, int]:
    if kind == PayItemKind.STATUTORY:
        return (0, STATUTORY_ORDER.index(code) if code in STATUTORY_ORDER else 99)
    if kind == PayItemKind.EMPLOYER:
        return (0, EMPLOYER_ORDER.index(code) if code in EMPLOYER_ORDER else 99)
    return (1, 0)


def employer_party(organisation: Any) -> StubParty:
    from numo9.orgsettings.service import get_settings
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        settings = get_settings(organisation)
    city = " ".join(
        f"{settings.mailing_city} {settings.mailing_province or ''} "
        f"{settings.mailing_postal_code}".split()
    )
    address = tuple(part for part in (settings.mailing_line1, settings.mailing_line2, city) if part)
    return StubParty(
        name=settings.legal_name or settings.display_name or organisation.name, address=address
    )


def employee_party(line: PayRunLine) -> StubParty:
    worker = line.worker
    city = " ".join(f"{worker.city} {worker.province or ''} {worker.postal_code}".split())
    address = tuple(part for part in (worker.address_line1, worker.address_line2, city) if part)
    department = line.department
    return StubParty(
        name=str(worker.display_name),
        address=address,
        number=worker.employee_number or "",
        department=str(department.name) if department is not None else "",
        language=str(worker.language or ""),
    )


def vacation_for(run: PayRun, worker: Any) -> StubVacation | None:
    """The worker's vacation balance after this pay (module docstring); None without a vacation
    policy."""
    from numo9.holidays.vacation import source_key, vacation_policy
    from numo9.leave.accrual import policies_for
    from numo9.leave.ledger import balance
    from numo9.leave.models import EntryKind, LeaveEntry, LeaveType

    policy = vacation_policy(worker, run.pay_date)
    if policy is None:
        found = policies_for(worker, run.pay_date, LeaveType.VACATION)
        policy = found[0] if found else None
    if policy is None:
        return None
    after = balance(worker, policy, as_of=max(run.pay_date, run.period_end))
    accrued = LeaveEntry.objects.filter(
        worker=worker, policy=policy, kind=EntryKind.ACCRUAL, source_key=source_key(run)
    ).aggregate(amount=models.Sum("amount"), hours=models.Sum("hours"), count=models.Count("id"))
    carries_amount = LeaveEntry.objects.filter(
        worker=worker, policy=policy, amount__isnull=False
    ).exists()
    return StubVacation(
        policy=str(policy.name),
        days=after.days,
        hours=after.hours,
        amount=after.amount if carries_amount else None,
        accrued_amount=accrued["amount"] if accrued["count"] else None,
        accrued_hours=accrued["hours"] if accrued["count"] else None,
    )


def _sections(
    line: PayRunLine,
    items: list[PayRunItem],
    ytd: dict[str, Any],
    *,
    include_employer: bool,
) -> list[StubSection]:
    rows: dict[str, StubRow] = {}
    order: dict[str, tuple[int, int, int]] = {}
    for position, item in enumerate(items):
        key = _row_key(item.kind, item.code, item.item_type_id)
        row = rows.get(key)
        if row is None:
            row = rows[key] = StubRow(
                key=key,
                kind=item.kind,
                code=item.code,
                label=_label(item.kind, item.code, item.item_type, item.description, line.province),
            )
            order[key] = (*_order(item.kind, item.code), position)
        row.current += Decimal(item.amount)
        if item.quantity is not None:
            row.quantity = (row.quantity or ZERO) + Decimal(item.quantity)
        row.rate = Decimal(item.rate) if item.rate is not None else row.rate
    for key, (amount, kind, code, item_type_id) in ytd.items():
        if key not in rows:
            if not amount:
                continue
            from .models import PayItemType

            item_type = (
                PayItemType._base_manager.filter(pk=item_type_id).first() if item_type_id else None
            )
            rows[key] = StubRow(
                key=key,
                kind=kind,
                code=code,
                label=_label(kind, code, item_type, "", line.province),
            )
            order[key] = (*_order(kind, code), 10_000 + len(order))
        rows[key].ytd = Decimal(amount)
    titles = section_titles()
    sections: list[StubSection] = []
    for section_key, kinds in SECTIONS:
        if section_key == "employer" and not include_employer:
            continue
        members = sorted(
            (row for row in rows.values() if row.kind in kinds),
            key=lambda row: (kinds.index(row.kind), *order[row.key]),
        )
        if members:
            sections.append(StubSection(section_key, titles[section_key], members))
    return sections


def _build(
    run: PayRun,
    line: PayRunLine,
    items: list[PayRunItem],
    ytd: dict[str, Any],
    sums: dict[str, Any] | None,
    employer: StubParty,
    *,
    include_employer: bool,
) -> StubData:
    from django.utils import translation

    from numo9.i18n.locale import normalise_locale
    from numo9.people import pii
    from numo9.people.models import PayMethod

    worker = line.worker
    # The stub is the employee's document: its labels are in the employee's language.
    with translation.override(normalise_locale(worker.language) or "en-ca"):
        sections = _sections(line, items, ytd, include_employer=include_employer)
    reimbursements = sum(
        (Decimal(i.amount) for i in items if i.kind == PayItemKind.REIMBURSEMENT), ZERO
    )
    method = worker.pay_method or PayMethod.DIRECT_DEPOSIT
    return StubData(
        run_id=str(run.public_id),
        run_number=run.number,
        run_type=run.run_type,
        line_id=line.pk,
        worker_id=str(worker.public_id),
        period_start=run.period_start,
        period_end=run.period_end,
        pay_date=run.pay_date,
        province=line.province,
        employer=employer,
        employee=employee_party(line),
        sections=sections,
        gross=Decimal(line.gross),
        gross_ytd=(sums or {}).get("gross") or ZERO,
        deductions=Decimal(line.employee_deductions),
        deductions_ytd=(sums or {}).get("deductions") or ZERO,
        reimbursements=reimbursements,
        benefits=Decimal(line.benefits),
        employer_contributions=Decimal(line.employer_contributions),
        net=Decimal(line.net),
        net_ytd=(sums or {}).get("net") or ZERO,
        hours=Decimal(line.hours),
        pay_method=method,
        deposit_account=pii.bank_masked(worker) if method == PayMethod.DIRECT_DEPOSIT else "",
        vacation=vacation_for(run, worker),
    )


def _lines(run: PayRun, only: Iterable[int] | None = None) -> list[PayRunLine]:
    rows = run.lines.select_related("worker", "department").prefetch_related(
        models.Prefetch(
            "items",
            queryset=PayRunItem.objects.select_related("item_type").order_by("sort", "id"),
        )
    )
    if only is not None:
        rows = rows.filter(pk__in=list(only))
    return list(rows.order_by("worker__legal_last_name", "worker__legal_first_name", "id"))


def assemble_run(
    run: PayRun,
    *,
    include_employer: bool = True,
    lines: Iterable[int] | None = None,
    reissue: bool = False,
) -> list[StubData]:
    """One ``StubData`` per line of ``run`` (or of the line ids ``lines``), YTD in two queries;
    ``reissue``: the YTD counts every posted run of the pay date (``ytd_lines``)."""
    from numo9.tenancy.context import org_context

    with org_context(run.organisation):
        found = _lines(run, lines)
        if not found:
            return []
        items_ytd, sums = _ytd_by_worker(
            run, [line.worker_id for line in found], same_day_all=reissue
        )
        employer = employer_party(run.organisation)
        return [
            _build(
                run,
                line,
                list(line.items.all()),
                items_ytd.get(line.worker_id, {}),
                sums.get(line.worker_id),
                employer,
                include_employer=include_employer,
            )
            for line in found
        ]


def _dec(value: Any) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value))


def from_dict(body: dict[str, Any], *, line_id: int = 0) -> StubData:
    """A ``StubData`` back from its ``as_dict()`` JSON (a generated stub's issued figures)."""
    run, totals = body["run"], body["totals"]

    def party(values: dict[str, Any]) -> StubParty:
        return StubParty(
            name=values.get("name", ""),
            address=tuple(values.get("address") or ()),
            number=values.get("number", ""),
            department=values.get("department", ""),
            language=values.get("language", ""),
        )

    sections = [
        StubSection(
            section["key"],
            section["title"],
            [
                StubRow(
                    key=row["key"],
                    kind=row["kind"],
                    code=row["code"],
                    label=row["label"],
                    current=_dec(row["current"]) or ZERO,
                    ytd=_dec(row["ytd"]) or ZERO,
                    quantity=_dec(row.get("quantity")),
                    rate=_dec(row.get("rate")),
                )
                for row in section["rows"]
            ],
        )
        for section in body.get("sections", [])
    ]
    vacation = body.get("vacation")
    deposit = body.get("deposit") or {}
    return StubData(
        run_id=run["id"],
        run_number=run["number"],
        run_type=run["run_type"],
        line_id=line_id,
        worker_id=body.get("worker", ""),
        period_start=dt.date.fromisoformat(run["period_start"]),
        period_end=dt.date.fromisoformat(run["period_end"]),
        pay_date=dt.date.fromisoformat(run["pay_date"]),
        province=body.get("province", ""),
        employer=party(body.get("employer") or {}),
        employee=party(body.get("employee") or {}),
        sections=sections,
        gross=_dec(totals["gross"]) or ZERO,
        gross_ytd=_dec(totals["gross_ytd"]) or ZERO,
        deductions=_dec(totals["deductions"]) or ZERO,
        deductions_ytd=_dec(totals["deductions_ytd"]) or ZERO,
        reimbursements=_dec(totals["reimbursements"]) or ZERO,
        benefits=_dec(totals["benefits"]) or ZERO,
        employer_contributions=_dec(totals["employer_contributions"]) or ZERO,
        net=_dec(totals["net"]) or ZERO,
        net_ytd=_dec(totals["net_ytd"]) or ZERO,
        hours=_dec(totals["hours"]) or ZERO,
        pay_method=deposit.get("method", ""),
        deposit_account=deposit.get("account", ""),
        vacation=(
            StubVacation(
                policy=vacation["policy"],
                days=_dec(vacation["days"]) or ZERO,
                hours=_dec(vacation["hours"]) or ZERO,
                amount=_dec(vacation.get("amount")),
                accrued_amount=_dec(vacation.get("accrued_amount")),
                accrued_hours=_dec(vacation.get("accrued_hours")),
            )
            if vacation
            else None
        ),
    )


def assemble(line: PayRunLine, *, include_employer: bool = True) -> StubData:
    """The stub of one line (module docstring)."""
    return assemble_run(line.run, include_employer=include_employer, lines=[line.pk])[0]


__all__ = [
    "CODE_LABELS",
    "SECTIONS",
    "StubData",
    "StubParty",
    "StubRow",
    "StubSection",
    "StubVacation",
    "assemble",
    "assemble_run",
    "from_dict",
    "vacation_for",
    "ytd_lines",
]
