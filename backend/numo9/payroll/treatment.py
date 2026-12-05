"""How a pay-run item is treated for tax, pension, insurance and vacation pay (N-03).

``treatment_of(item)`` → ``Treatment`` (frozen flags) from the item's ``PayItemType``; an item
without a type (N-02's generated items, items typed by a person with a bare code) takes the
system type of the same code when the organisation has one, else the default of its kind:

- earning — ordinary wages: taxable (federal, provincial, Québec), pensionable, EI- and
  QPIP-insurable, vacationable;
- benefit — a non-cash taxable benefit: taxable, pensionable, QPIP-insurable, not EI-insurable;
- deduction — post-tax (reduces no base); statutory, employer and reimbursement items — none.

The taxable-benefit service (``numo9.payroll.benefits``, N-03-T08) builds the line's bases from
these flags; percentage items (vacation pay) read ``vacationable``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .models import DEDUCTION_CATEGORIES, PayItemCategory, PayItemKind


@dataclass(frozen=True)
class Treatment:
    category: str
    taxable_federal: bool = False
    taxable_provincial: bool = False
    taxable_quebec: bool = False
    pensionable: bool = False
    insurable: bool = False
    qpip_insurable: bool = False
    vacationable: bool = False
    non_cash: bool = False
    insurable_with_cash_pay: bool = False

    @property
    def is_deduction(self) -> bool:
        return self.category in DEDUCTION_CATEGORIES

    @property
    def is_pre_tax(self) -> bool:
        return self.category == PayItemCategory.PRE_TAX_DEDUCTION


FLAGS: tuple[str, ...] = (
    "taxable_federal",
    "taxable_provincial",
    "taxable_quebec",
    "pensionable",
    "insurable",
    "qpip_insurable",
    "vacationable",
    "non_cash",
    "insurable_with_cash_pay",
)

WAGES = Treatment(
    PayItemCategory.EARNING,
    taxable_federal=True,
    taxable_provincial=True,
    taxable_quebec=True,
    pensionable=True,
    insurable=True,
    qpip_insurable=True,
    vacationable=True,
)
NON_CASH_BENEFIT = Treatment(
    PayItemCategory.TAXABLE_BENEFIT,
    taxable_federal=True,
    taxable_provincial=True,
    taxable_quebec=True,
    pensionable=True,
    qpip_insurable=True,
    non_cash=True,
)
DEFAULTS: dict[str, Treatment] = {
    PayItemKind.EARNING: WAGES,
    PayItemKind.BENEFIT: NON_CASH_BENEFIT,
    PayItemKind.DEDUCTION: Treatment(PayItemCategory.POST_TAX_DEDUCTION),
    PayItemKind.REIMBURSEMENT: Treatment(PayItemCategory.REIMBURSEMENT),
    PayItemKind.EMPLOYER: Treatment(PayItemCategory.EMPLOYER_CONTRIBUTION),
    PayItemKind.STATUTORY: Treatment("statutory"),
}


def of_type(item_type: Any) -> Treatment:
    return Treatment(item_type.category, **{f: bool(getattr(item_type, f)) for f in FLAGS})


def treatment_of(item: Any, by_code: dict[str, Any] | None = None) -> Treatment:
    """The item's treatment (module docstring). ``by_code`` — the organisation's types by code
    (looked up when not given)."""
    if item.item_type_id:
        return of_type(item.item_type)
    if by_code is None:
        from .models import PayItemType

        found = PayItemType.objects.filter(
            organisation_id=item.organisation_id, code=item.code, deleted_at__isnull=True
        ).first()
    else:
        found = by_code.get(item.code)
    if found is not None and found.kind == item.kind:
        return of_type(found)
    return DEFAULTS.get(item.kind, Treatment(str(item.kind)))
