"""Pay item calculation (N-03-T07): a worker's pay items become pay-run items.

``apply_pay_items(run, line)`` is registered **first** among the pay-run calculators
(``numo9.payroll.runs.CALCULATORS``, before N-04's statutory engine) and as a population hook
(``numo9.payroll.population.POPULATION_HOOKS``), so a draft run shows the items as soon as it is
populated and every (re)calculation refreshes them:

1. the organisation's system types exist (``ensure_system_item_types``, lazy);
2. N-02's generated regular pay (``salary`` / ``hourly``) is linked to its system type;
3. the items generated from pay items last time (``source`` set, not typed by a person) are
   removed, then each ``WorkerPayItem`` of the worker **in force during the period** whose type
   is active is calculated again — regular runs only (off-cycle runs take items by hand);
   frequency *every pay*; *monthly* — only in the first regular run of the schedule whose pay
   date falls in that calendar month; *once* — only if no other live run already has it;
4. by the type's calculation — **fixed**: the amount; **hours × rate × multiplier**: the hours ×
   the item's rate (else the worker's hourly rate on the line) × the type's multiplier
   (overtime 10 h × 25.00 × 1.5 = 375.00); **percentage**: rate % × the base — gross earnings,
   regular pay, vacationable earnings or another type's items on the line (an RRSP match) —
   worked out after the other items, in the types' order (employer contributions last);
   **formula**: the handler registered for it (``FORMULAS``: automobile, group term life,
   housing, allowances, RRSP match — N-03-T09 … T11), else the amount the calculator stored on
   the pay item.

Amounts are rounded once, to the cent, half up. Each run item carries ``item_type`` (its
treatment and slip boxes), ``source`` (the pay item), the type's code, display name and GL
account. ``add_typed_item(line, item_type, …)`` adds a one-off typed item by hand (the hours
grid) with the same arithmetic.

Refusals: ``payroll.pay_item.no_rate`` (hours without any hourly rate), ``payroll.pay_item.
formula`` (a formula with neither a handler nor an amount).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import models
from django.utils.translation import gettext as _

from .models import (
    CalcMethod,
    PayItemCategory,
    PayItemFrequency,
    PayItemKind,
    PayItemType,
    PayRun,
    PayRunItem,
    PayRunLine,
    PayRunStatus,
    PayRunType,
    PercentBase,
    WorkerPayItem,
)
from .runs import PayRunRefused

CENT = Decimal("0.01")
HUNDRED = Decimal("100")
#: N-02's generated regular-pay codes, linked to the system types of the same code.
REGULAR_CODES: tuple[str, ...] = ("salary", "hourly")


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class FormulaContext:
    run: PayRun
    line: PayRunLine
    assignment: WorkerPayItem | None
    item_type: PayItemType


@dataclass
class ItemValues:
    """What a calculation produces for one run item."""

    amount: Decimal
    quantity: Decimal | None = None
    rate: Decimal | None = None
    description: str = ""
    detail: dict[str, Any] = field(default_factory=dict)


#: formula code → ``handler(context) -> ItemValues | None`` (None: nothing this period).
Handler = Callable[[FormulaContext], "ItemValues | None"]
FORMULAS: dict[str, Handler] = {}


def register_formula(code: str, handler: Handler) -> None:
    FORMULAS[code] = handler


# ---- which pay items apply ------------------------------------------------------------------


def assignments_for(run: PayRun, line: PayRunLine) -> list[WorkerPayItem]:
    """The worker's live pay items in force during the run's period, of active types."""
    rows = (
        WorkerPayItem.objects.filter(
            worker_id=line.worker_id,
            deleted_at__isnull=True,
            effective_from__lte=run.period_end,
            item_type__deleted_at__isnull=True,
            item_type__active=True,
        )
        .filter(models.Q(effective_to__isnull=True) | models.Q(effective_to__gte=run.period_start))
        .select_related("item_type", "item_type__base_type", "item_type__gl_account")
        .order_by("item_type__sort", "effective_from", "id")
    )
    return [row for row in rows if _due(run, row)]


def _live_runs() -> Any:
    return PayRun._base_manager.filter(deleted_at__isnull=True).exclude(status=PayRunStatus.VOIDED)


def _first_pay_of_month(run: PayRun) -> bool:
    first_day = run.pay_date.replace(day=1)
    earlier = _live_runs().filter(
        schedule_id=run.schedule_id,
        run_type=PayRunType.REGULAR,
        pay_date__gte=first_day,
        pay_date__lt=run.pay_date,
    )
    return not earlier.exists()


def _due(run: PayRun, row: WorkerPayItem) -> bool:
    if run.run_type != PayRunType.REGULAR:
        return False
    if row.frequency == PayItemFrequency.MONTHLY:
        return _first_pay_of_month(run)
    if row.frequency == PayItemFrequency.ONCE:
        taken = PayRunItem.objects.filter(
            source=row,
            line__run__in=_live_runs(),
        ).exclude(line__run=run)
        return not taken.exists()
    return True


# ---- arithmetic ------------------------------------------------------------------------------


def _hourly_rate(line: PayRunLine) -> Decimal | None:
    from .models import PayBasis

    if line.pay_basis == PayBasis.HOURLY and line.rate is not None:
        return Decimal(line.rate)
    return None


def _no_rate(line: PayRunLine, item_type: PayItemType) -> PayRunRefused:
    return PayRunRefused(
        _(
            "%(item)s for %(worker)s needs an hourly rate: enter the rate on the pay item (the "
            "employee isn't paid by the hour)."
        ),
        code="payroll.pay_item.no_rate",
        params={"item": item_type.name, "worker": str(line.worker)},
    )


def hours_values(
    line: PayRunLine, item_type: PayItemType, hours: Decimal, rate: Decimal | None
) -> ItemValues:
    """Hours × rate × the type's multiplier (the shown rate includes the multiplier)."""
    hourly = rate if rate is not None else _hourly_rate(line)
    if hourly is None:
        raise _no_rate(line, item_type)
    multiplier = Decimal(item_type.multiplier)
    return ItemValues(
        amount=money(Decimal(hours) * Decimal(hourly) * multiplier),
        quantity=Decimal(hours),
        rate=Decimal(hourly) * multiplier,
        detail={"hours": f"{hours}", "hourly_rate": f"{hourly}", "multiplier": f"{multiplier}"},
    )


def _items(line: PayRunLine) -> list[PayRunItem]:
    return list(line.items.select_related("item_type"))


def percent_base(line: PayRunLine, item_type: PayItemType) -> Decimal:
    """The amount a percentage type applies to, from the line's items as they stand."""
    from .treatment import treatment_of

    base = item_type.percent_base
    total = Decimal("0")
    for item in _items(line):
        if base == PercentBase.ITEM_TYPE:
            if item.item_type_id == item_type.base_type_id:
                total += Decimal(item.amount)
            continue
        if item.kind != PayItemKind.EARNING or item.item_type_id == item_type.pk:
            continue
        if _counts_toward(base, item, treatment_of):
            total += Decimal(item.amount)
    return total


def _counts_toward(base: str, item: PayRunItem, treatment_of: Any) -> bool:
    if base == PercentBase.GROSS:
        return True
    if base == PercentBase.REGULAR:
        return item.code in REGULAR_CODES
    return base == PercentBase.VACATIONABLE and bool(treatment_of(item).vacationable)


def percent_values(line: PayRunLine, item_type: PayItemType, rate: Decimal) -> ItemValues:
    base = percent_base(line, item_type)
    return ItemValues(
        amount=money(base * Decimal(rate) / HUNDRED),
        quantity=money(base),
        rate=Decimal(rate),
        detail={"base": f"{money(base)}", "percent": f"{rate}"},
    )


def values_for(run: PayRun, line: PayRunLine, row: WorkerPayItem) -> ItemValues | None:
    """The run item a pay item produces this period (module docstring, step 4)."""
    kind = row.item_type
    method = kind.calc_method
    if method == CalcMethod.HOURS:
        return hours_values(line, kind, Decimal(row.quantity or 0), row.rate)
    if method == CalcMethod.PERCENT:
        return percent_values(line, kind, Decimal(row.rate or 0))
    if method == CalcMethod.FORMULA:
        handler = FORMULAS.get(kind.formula)
        if handler is not None:
            return handler(FormulaContext(run, line, row, kind))
        if row.amount is None:
            raise PayRunRefused(
                _(
                    "%(item)s for %(worker)s has no amount: open the calculator on the pay item "
                    "and use its result."
                ),
                code="payroll.pay_item.formula",
                params={"item": kind.name, "worker": str(line.worker)},
            )
    return ItemValues(amount=money(Decimal(row.amount or 0)))


# ---- the calculator ---------------------------------------------------------------------------


def _system_type(organisation_id: int, code: str) -> PayItemType | None:
    found: PayItemType | None = PayItemType.objects.filter(
        organisation_id=organisation_id, code=code, deleted_at__isnull=True
    ).first()
    return found


def link_regular_items(line: PayRunLine) -> None:
    """N-02's generated salary / hourly items take their system type."""
    for code in REGULAR_CODES:
        items = line.items.filter(code=code, item_type__isnull=True, kind=PayItemKind.EARNING)
        if items.exists():
            kind = _system_type(line.organisation_id, code)
            if kind is not None:
                items.update(item_type=kind)


def _create(
    line: PayRunLine, row: WorkerPayItem | None, kind: PayItemType, values: ItemValues, sort: int
) -> PayRunItem:
    from .item_seed import display_name

    item = PayRunItem(
        organisation_id=line.organisation_id,
        line=line,
        kind=kind.kind,
        code=kind.code,
        item_type=kind,
        source=row,
        description=values.description or display_name(kind),
        quantity=values.quantity,
        rate=values.rate,
        amount=values.amount,
        account=kind.gl_account,
        manual=False,
        sort=sort,
    )
    item.save()
    return item


def _tier(row: WorkerPayItem) -> int:
    """Calculation order: amounts first, then percentages, then employer contributions (an RRSP
    match needs the employee's RRSP deduction)."""
    if row.item_type.category == PayItemCategory.EMPLOYER_CONTRIBUTION:
        return 2
    return 1 if row.item_type.calc_method == CalcMethod.PERCENT else 0


def apply_pay_items(run: PayRun, line: PayRunLine) -> None:
    """The calculator (module docstring)."""
    from .item_seed import ensure_system_item_types
    from .runs import run_memo

    # Once per calculation, not once per line (N-04-T19 timing).
    run_memo(run, "system_item_types", lambda: ensure_system_item_types(run.organisation))
    link_regular_items(line)
    line.items.filter(source__isnull=False, manual=False).delete()
    rows = assignments_for(run, line)
    sort = 10
    for row in sorted(rows, key=_tier):  # stable: the types' order within a tier
        values = values_for(run, line, row)
        if values is None:
            continue
        _create(line, row, row.item_type, values, sort)
        sort += 1


def add_typed_item(
    line: PayRunLine,
    item_type: PayItemType,
    *,
    amount: Decimal | None = None,
    quantity: Decimal | None = None,
    rate: Decimal | None = None,
    description: str = "",
) -> PayRunItem:
    """A one-off item of ``item_type`` typed by a person; the amount follows the type's
    calculation (hours × rate × multiplier, % of its base, else the amount given)."""
    from .item_seed import display_name
    from .runs import add_item

    if item_type.calc_method == CalcMethod.HOURS and quantity is not None:
        values = hours_values(line, item_type, Decimal(quantity), rate)
    elif item_type.calc_method == CalcMethod.PERCENT and rate is not None:
        values = percent_values(line, item_type, Decimal(rate))
    else:
        values = ItemValues(amount=money(Decimal(amount or 0)), quantity=quantity, rate=rate)
    return add_item(
        line,
        kind=item_type.kind,
        code=item_type.code,
        amount=values.amount,
        description=description or display_name(item_type),
        quantity=values.quantity,
        rate=values.rate,
        account=item_type.gl_account,
        item_type=item_type,
    )
