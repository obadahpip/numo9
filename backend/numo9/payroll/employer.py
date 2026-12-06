"""Employer contributions (N-03-T11): employer health tax, workers' compensation and the RRSP
match, from the organisation's ``EmployerContributionRate`` rows — rates and thresholds are data.

``apply_employer_contributions(run, line)`` is a pay-run calculator (after the pay items, before
the bases): for each active employer contribution type of the organisation with the ``eht`` or
``workers_comp`` formula and a rate in force on the pay date for the line's province (or for
every province), it adds an employer item (kind ``employer``, the type's code — the GL mapping
credits EHT payable / workers' compensation payable). Reversal runs are left alone (they negate
the original's items).

- **Employer health tax** — on remuneration (cash earnings + taxable benefits) in the province
  above the employer's ``annual_exemption`` for the calendar year of the pay date, counted in pay
  order across the organisation's live runs (earlier pay dates, then earlier runs, then earlier
  lines of this run): ``rate × (max(0, before + this − exemption) − max(0, before − exemption))``.
  Ontario: 1,000,000.00 already paid this year, 990,000.00 before this line and 20,000.00 on it
  → 1.95 % × 10,000.00 = 195.00;
- **Workers' compensation** — ``rate`` × the worker's cash earnings up to the yearly
  ``max_assessable`` per worker (counted across the worker's earlier runs of the year);
- **RRSP match** (``FORMULAS["rrsp_match"]``, a worker's pay item) — the pay item's rate (%) or
  the rate row's × the employee's RRSP deduction on the line (the type's base type, else the
  ``rrsp`` items), capped per pay at ``cap_percent_of_gross`` × gross pay and per year at
  ``annual_cap``.

``ensure_default_rates(organisation)`` seeds ``data/employer_contribution_defaults.json`` (the
Ontario EHT, unconfirmed) when the system types are first created.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import ROUND_HALF_UP, Decimal
from functools import partial
from pathlib import Path
from typing import Any

from django.db import models

from .models import (
    EmployerContributionRate,
    Formula,
    PayItemCategory,
    PayItemKind,
    PayItemType,
    PayRun,
    PayRunItem,
    PayRunLine,
    PayRunStatus,
    PayRunType,
)

CENT = Decimal("0.01")
ZERO = Decimal("0")
DEFAULTS_FILE = Path(__file__).parent / "data" / "employer_contribution_defaults.json"
AUTOMATIC: tuple[str, ...] = (Formula.EHT, Formula.WORKERS_COMP)


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def rate_for(
    item_type: PayItemType, province: str, day: dt.date
) -> EmployerContributionRate | None:
    """The row in force on ``day`` for the province (a province's own row wins over "all")."""
    rows = (
        EmployerContributionRate.objects.filter(
            item_type=item_type, deleted_at__isnull=True, effective_from__lte=day
        )
        .filter(models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=day))
        .filter(models.Q(jurisdiction=province) | models.Q(jurisdiction=""))
    )
    found: EmployerContributionRate | None = rows.order_by("-jurisdiction").first()
    return found


# ---- year-to-date ----------------------------------------------------------------------------


def _earlier_lines(run: PayRun, line: PayRunLine) -> Any:
    """Lines paid before this one in the pay date's year (module docstring order)."""
    year_start = dt.date(run.pay_date.year, 1, 1)
    live = (
        PayRunLine.objects.filter(
            organisation_id=line.organisation_id,
            run__deleted_at__isnull=True,
            run__pay_date__gte=year_start,
        )
        # A reversed run is voided and its reversal negates it: both stay out.
        .exclude(run__status=PayRunStatus.VOIDED)
        .exclude(run__run_type=PayRunType.REVERSAL)
    )
    return live.filter(
        models.Q(run__pay_date__lt=run.pay_date)
        | models.Q(run__pay_date=run.pay_date, run_id__lt=run.pk)
        | models.Q(run_id=run.pk, pk__lt=line.pk)
    )


def _line_amounts(line: PayRunLine) -> tuple[Decimal, Decimal]:
    """(cash earnings, taxable benefits) of a line from its items as they stand."""
    cash = benefits = ZERO
    for kind, amount in line.items.values_list("kind", "amount"):
        if kind == PayItemKind.EARNING:
            cash += Decimal(amount)
        elif kind == PayItemKind.BENEFIT:
            benefits += Decimal(amount)
    return cash, benefits


def _sum(rows: Any, *fields: str) -> Decimal:
    total = ZERO
    for field in fields:
        value = rows.aggregate(total=models.Sum(field))["total"]
        total += Decimal(value or 0)
    return total


# ---- the calculator ----------------------------------------------------------------------------


def eht_amount(run: PayRun, line: PayRunLine, row: EmployerContributionRate) -> Decimal:
    cash, benefits = _line_amounts(line)
    this = cash + benefits
    earlier = _earlier_lines(run, line)
    if row.jurisdiction:
        earlier = earlier.filter(province=row.jurisdiction)
    before = _sum(earlier, "gross", "benefits")
    exemption = Decimal(row.annual_exemption or 0)
    assessable = max(ZERO, before + this - exemption) - max(ZERO, before - exemption)
    return money(Decimal(row.rate) * assessable)


def workers_comp_amount(run: PayRun, line: PayRunLine, row: EmployerContributionRate) -> Decimal:
    cash, _benefits = _line_amounts(line)
    if row.max_assessable is None:
        return money(Decimal(row.rate) * cash)
    before = _sum(_earlier_lines(run, line).filter(worker_id=line.worker_id), "gross")
    cap = Decimal(row.max_assessable)
    assessable = min(before + cash, cap) - min(before, cap)
    return money(Decimal(row.rate) * max(ZERO, assessable))


AMOUNTS = {Formula.EHT: eht_amount, Formula.WORKERS_COMP: workers_comp_amount}


def apply_employer_contributions(run: PayRun, line: PayRunLine) -> None:
    """The calculator (module docstring)."""
    if run.run_type == PayRunType.REVERSAL:
        return
    stale = list(
        line.items.filter(
            item_type__formula__in=AUTOMATIC, source__isnull=True, manual=False
        ).values_list("pk", flat=True)
    )
    if stale:  # ids first: a DELETE … IN (SELECT … JOIN) ran ~40 ms a line (N-04-T19 timing)
        PayRunItem.objects.filter(pk__in=stale).delete()
    from .runs import run_memo

    # Looked up once per calculation, not once per line (N-04-T19 timing).
    types = run_memo(
        run,
        "employer_types",
        lambda: list(
            PayItemType.objects.filter(
                organisation_id=line.organisation_id,
                category=PayItemCategory.EMPLOYER_CONTRIBUTION,
                formula__in=AUTOMATIC,
                active=True,
                deleted_at__isnull=True,
            )
            .select_related("gl_account")
            .order_by("sort", "id")
        ),
    )
    sort = 80
    for kind in types:
        row = run_memo(
            run,
            ("employer_rate", kind.pk, line.province),
            partial(rate_for, kind, line.province, run.pay_date),
        )
        if row is None:
            continue
        amount = AMOUNTS[kind.formula](run, line, row)
        if not amount:
            continue
        from .item_seed import display_name

        PayRunItem(
            organisation_id=line.organisation_id,
            line=line,
            kind=PayItemKind.EMPLOYER,
            code=kind.code,
            item_type=kind,
            description=display_name(kind),
            rate=Decimal(row.rate),
            amount=amount,
            account=kind.gl_account,
            manual=False,
            sort=sort,
        ).save()
        sort += 1


def rrsp_match(context: Any) -> Any:
    """``FORMULAS["rrsp_match"]`` (module docstring)."""
    from .items import ItemValues

    run, line, assignment, kind = context.run, context.line, context.assignment, context.item_type
    row = rate_for(kind, line.province, run.pay_date)
    if assignment is not None and assignment.rate is not None:
        rate = Decimal(assignment.rate) / Decimal("100")
    elif row is not None:
        rate = Decimal(row.rate)
    else:
        return None
    deductions = line.items.filter(kind=PayItemKind.DEDUCTION)
    if kind.base_type_id:
        deductions = deductions.filter(item_type_id=kind.base_type_id)
    else:
        deductions = deductions.filter(code="rrsp")
    base = _sum(deductions, "amount")
    match = money(base * rate)
    if row is not None and row.cap_percent_of_gross is not None:
        cash, _benefits = _line_amounts(line)
        match = min(match, money(cash * Decimal(row.cap_percent_of_gross)))
    if row is not None and row.annual_cap is not None:
        earlier = PayRunItem.objects.filter(
            line__in=_earlier_lines(run, line).filter(worker_id=line.worker_id),
            item_type=kind,
        )
        left = max(ZERO, Decimal(row.annual_cap) - _sum(earlier, "amount"))
        match = min(match, left)
    if not match:
        return None
    return ItemValues(amount=match, quantity=base, rate=rate * 100)


def ensure_default_rates(
    organisation: Any, eht_type: PayItemType
) -> list[EmployerContributionRate]:
    """Seed the default rates of a newly created EHT type (module docstring)."""
    data = json.loads(DEFAULTS_FILE.read_text(encoding="utf-8"))
    created: list[EmployerContributionRate] = []
    for spec in data["rates"]:
        if spec["type"] != eht_type.code:
            continue
        row = EmployerContributionRate(
            organisation=organisation,
            item_type=eht_type,
            jurisdiction=spec["jurisdiction"],
            rate=Decimal(spec["rate"]),
            annual_exemption=Decimal(spec["annual_exemption"]),
            effective_from=dt.date.fromisoformat(spec["effective_from"]),
            source=spec["source"][:300],
            confirmed=False,
        )
        row.full_clean()
        row.save()
        created.append(row)
    return created
