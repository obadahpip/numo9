"""Year-to-date accumulator (N-04-T03, ADR-0016).

``ytd_for(worker, organisation, pay_date, before=run)`` → ``YTD``: the worker's amounts with one
**employer** in one **tax year**, summed over the worker's pay-run lines:

- **employer** — the organisation (one legal employer, one Business Number); the RP payroll
  program account in force on the pay date is recorded (``payroll_account``) for the trace and the
  slips. CPP / EI maxima are per employer, not per RP account, so every RP account of the
  organisation counts;
- **tax year** — the pay date's calendar year (N-01): lines of runs paid from 1 January to the pay
  date;
- **posted lines** — runs posted or paid with a pay date up to the pay date. A voided run and
  its reversal run net to zero and both stay out; discarded (archived) runs too;
- **runs in progress** (``include_pending``, default) — runs already calculated, submitted or
  approved that come **before** ``before`` (earlier pay date, or the same pay date and created
  earlier), so two runs prepared at once can't both take the room left under a maximum. Drafts
  carry no calculated deductions and stay out. ``pending_lines`` says how many were counted;
- ``before`` itself is never counted: the line being calculated is "this period".

Amounts: the bases stored on each line (``PayRunLine.bases``: pensionable, insurable,
QPIP-insurable, taxable federal / provincial — worked out from the items when a line has none)
and the statutory items by code (``cpp``, ``cpp2``, ``qpp``, ``qpp2``, ``ei``, ``qpip``,
``federal_tax`` / ``income_tax``, ``provincial_tax`` / ``quebec_tax`` and the ``…_employer``
contributions).

Opening YTD (T-01-T43): amounts paid by another payroll system earlier in the tax year
(``numo9.payroll.ytd_opening.YtdOpening``) are added for pay dates after their ``as_at``.

Bonus method (N-04-T17): ``non_periodic`` (*B1*) and ``f5b`` sum the non-periodic payment and its
enhancement deduction stored in each line's trace.

``line_amounts(line)`` gives one line's contribution (the property tests sum them);
``plus(ytd, line)`` the YTD after a line (stubs, maxima badges).
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Iterable, Mapping
from decimal import Decimal
from typing import Any

from django.db import models
from django.db.models.fields.json import KT
from django.db.models.functions import Cast

from numo9.payroll.models import (
    POSTED_STATUSES,
    PayRun,
    PayRunItem,
    PayRunLine,
    PayRunStatus,
    PayRunType,
)

from .dto import YTD, ZERO

#: Statuses of a run in progress whose calculated deductions count (``include_pending``).
PENDING_STATUSES: frozenset[str] = frozenset(
    {PayRunStatus.CALCULATED, PayRunStatus.SUBMITTED, PayRunStatus.APPROVED}
)
#: YTD field ← ``PayRunLine.bases`` key.
BASE_FIELDS: dict[str, str] = {
    "pensionable": "pensionable",
    "insurable": "insurable",
    "qpip_insurable": "qpip_insurable",
    "taxable_federal": "taxable_federal",
    "taxable_provincial": "taxable_provincial",
}
#: YTD field ← item codes.
ITEM_FIELDS: dict[str, tuple[str, ...]] = {
    "cpp": ("cpp",),
    "cpp2": ("cpp2",),
    "qpp": ("qpp",),
    "qpp2": ("qpp2",),
    "ei": ("ei",),
    "qpip": ("qpip",),
    "cpp_employer": ("cpp_employer",),
    "cpp2_employer": ("cpp2_employer",),
    "qpp_employer": ("qpp_employer",),
    "qpp2_employer": ("qpp2_employer",),
    "ei_employer": ("ei_employer",),
    "qpip_employer": ("qpip_employer",),
    "federal_tax": ("federal_tax", "income_tax"),
    "provincial_tax": ("provincial_tax", "quebec_tax"),
}
#: YTD field ← ``PayRunLine.trace`` path (bonus method, N-04-T17): non-periodic payments (B1)
#: and the enhancement deductions on them (F5B).
TRACE_FIELDS: dict[str, str] = {
    "non_periodic": "trace__inputs__gross__bonus",
    "f5b": "trace__federal__f5b",
}
_CODE_FIELD: dict[str, str] = {code: name for name, codes in ITEM_FIELDS.items() for code in codes}
MONEY = models.DecimalField(max_digits=18, decimal_places=2)
PRECISE = models.DecimalField(max_digits=30, decimal_places=12)


def payroll_account(organisation: Any, day: dt.date) -> str:
    """The organisation's RP program account in force on ``day`` (display form), or ``""``."""
    from numo9.orgsettings.models import RegistrationStatus, RegistrationType, TaxRegistration
    from numo9.orgsettings.validators import display_registration_number

    rows = (
        TaxRegistration.objects.filter(organisation=organisation, type=RegistrationType.RP)
        .exclude(status=RegistrationStatus.CLOSED)
        .filter(models.Q(effective_from__isnull=True) | models.Q(effective_from__lte=day))
        .filter(models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=day))
        .order_by("-effective_from")
    )
    found = rows.first()
    return display_registration_number(found.type, found.number) if found is not None else ""


def earlier_lines(
    worker: Any,
    organisation: Any,
    pay_date: dt.date,
    *,
    before: PayRun | None = None,
    include_pending: bool = True,
) -> models.QuerySet[PayRunLine]:
    """The worker's lines that make up the YTD (module docstring)."""
    org_id = getattr(organisation, "pk", organisation)
    rows = (
        PayRunLine.objects.filter(
            organisation_id=org_id,
            worker=worker,
            run__deleted_at__isnull=True,
            run__pay_date__gte=dt.date(pay_date.year, 1, 1),
            run__pay_date__lte=pay_date,
        )
        .exclude(run__status=PayRunStatus.VOIDED)
        .exclude(run__run_type=PayRunType.REVERSAL)
    )
    statuses = set(POSTED_STATUSES) | (set(PENDING_STATUSES) if include_pending else set())
    rows = rows.filter(run__status__in=statuses)
    if before is not None:
        rows = rows.exclude(run_id=before.pk).filter(
            models.Q(run__pay_date__lt=before.pay_date)
            | models.Q(run__pay_date=before.pay_date, run_id__lt=before.pk)
            | models.Q(run__status__in=POSTED_STATUSES)
        )
    return rows


def _empty_bases(rows: models.QuerySet[PayRunLine]) -> list[PayRunLine]:
    return list(rows.filter(models.Q(bases={}) | models.Q(bases__isnull=True)))


def _bases_of(line: PayRunLine) -> Mapping[str, Any]:
    from numo9.payroll.benefits import bases_for

    return bases_for(line).as_dict()


def sums(rows: models.QuerySet[PayRunLine], *, with_counts: bool = False) -> dict[str, Decimal]:
    """The YTD amount fields summed over ``rows``; ``with_counts`` adds ``_lines`` / ``_pending``
    (the lines summed, those on runs in progress). The line ids are read first (one indexed
    query): no earlier line — the first pay of the year — answers zeros at once; otherwise one
    aggregate over the lines' bases and trace, one over their items by code (N-04-T19: a few
    cheap queries per line of a 500-employee run)."""
    totals: dict[str, Decimal] = dict.fromkeys([*BASE_FIELDS, *ITEM_FIELDS, *TRACE_FIELDS], ZERO)
    found = list(rows.values_list("pk", "run__status"))
    if with_counts:
        totals["_lines"] = Decimal(len(found))
        totals["_pending"] = Decimal(sum(1 for _pk, status in found if status in PENDING_STATUSES))
    if not found:
        return totals
    ids = [pk for pk, _status in found]
    lines = PayRunLine.objects.filter(pk__in=ids)
    aggregates = lines.aggregate(
        **{name: models.Sum(Cast(KT(f"bases__{key}"), MONEY)) for name, key in BASE_FIELDS.items()},
        **{name: models.Sum(Cast(KT(path), PRECISE)) for name, path in TRACE_FIELDS.items()},
    )
    for name, value in aggregates.items():
        totals[name] += Decimal(value or 0)
    for line in _empty_bases(lines):  # lines calculated before N-03 stored the bases
        for name, key in BASE_FIELDS.items():
            totals[name] += Decimal(str(_bases_of(line).get(key) or 0))
    by_code = (
        PayRunItem.objects.filter(line_id__in=ids, code__in=_CODE_FIELD)
        .values("code")
        .annotate(total=models.Sum("amount"))
    )
    for row in by_code:
        totals[_CODE_FIELD[row["code"]]] += Decimal(row["total"] or 0)
    return totals


def ytd_for(
    worker: Any,
    organisation: Any,
    pay_date: dt.date,
    *,
    before: PayRun | None = None,
    include_pending: bool = True,
    account: str | None = None,
) -> YTD:
    """The worker's YTD with ``organisation`` in the pay date's tax year (module docstring).
    ``account`` — the RP account when the caller already looked it up (a run's lines share it)."""
    rows = earlier_lines(
        worker, organisation, pay_date, before=before, include_pending=include_pending
    )
    totals = sums(rows, with_counts=True)
    count = int(totals.pop("_lines"))
    pending = int(totals.pop("_pending"))
    # T-01-T43: what another payroll system paid earlier in the year (``YtdOpening``).
    from numo9.payroll.ytd_opening import opening_amounts

    for name, amount in opening_amounts(worker, organisation, pay_date).items():
        if name in totals:
            totals[name] += amount
    return YTD(
        tax_year=pay_date.year,
        employer=int(getattr(organisation, "pk", organisation)),
        payroll_account=(
            account if account is not None else payroll_account(organisation, pay_date)
        ),
        lines=count,
        pending_lines=pending,
        **totals,
    )


def line_amounts(line: PayRunLine) -> dict[str, Decimal]:
    """One line's YTD amounts (the same rules as ``sums``)."""
    return sums(PayRunLine.objects.filter(pk=line.pk))


def plus(ytd: YTD, lines: Iterable[PayRunLine]) -> YTD:
    """``ytd`` with ``lines`` added (the YTD after this period)."""
    values = {name: getattr(ytd, name) for name in (*BASE_FIELDS, *ITEM_FIELDS, *TRACE_FIELDS)}
    count = ytd.lines
    for line in lines:
        for name, amount in line_amounts(line).items():
            values[name] += amount
        count += 1
    return dataclasses.replace(ytd, lines=count, **values)
