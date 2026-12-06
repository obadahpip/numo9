"""Taxable benefits and the bases of a pay-run line (N-03-T08).

``bases_for(line)`` → ``Bases``: the amounts the statutory engine (N-04) applies its rates to,
built from each item's treatment (``numo9.payroll.treatment``). ``record_bases(run, line)`` is
registered as a pay-run calculator right after the pay items (N-03-T07), so every calculated
line carries ``PayRunLine.bases`` (JSON, amounts as strings) for N-04, the "Explain" drawer and
the slips (N-08).

Rules (CRA T4130 and Revenu Québec, as GMA knows them; the treatment table is reviewed by the
client's accountant):

- **cash earnings** (earnings and cash taxable benefits such as allowances) add to each base
  their type marks: taxable federal and provincial income, CPP / QPP pensionable, EI insurable,
  QPIP insurable (Québec), vacationable;
- **non-cash taxable benefits** add to taxable income and pensionable earnings, **never** to EI
  insurable earnings — except board and lodging (``insurable_with_cash_pay``) when cash pay is
  paid in the same period; in Québec they add to QPIP-insurable earnings;
- **taxable employer contributions** (an RRSP match) are taxable benefits that also count as
  cash for EI when their type says so;
- **pre-tax deductions** (RRSP through payroll, union dues) reduce the income-tax bases they are
  marked for — never pensionable or insurable earnings;
- **Québec variants** — for a Québec line the provincial base is the Québec taxable income
  (``taxable_quebec``) and QPIP-insurable earnings are kept; elsewhere QPIP is zero. A benefit
  taxable in Québec only (private health plan) adds nothing outside Québec (warning
  ``payroll.benefit.quebec_only``);
- **warnings** (amber "Check", never blocking): ``payroll.benefit.no_cash`` — taxable benefits
  with no cash pay in the period (the deductions on the benefit can make net pay negative).

``Bases`` amounts are unrounded sums of rounded items; nothing here applies a rate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .models import PayItemKind, PayItemType, PayRun, PayRunLine
from .treatment import treatment_of

ZERO = Decimal("0.00")
QUEBEC = "QC"


@dataclass
class Bases:
    """The bases of one line (module docstring)."""

    province: str = ""
    gross_cash: Decimal = ZERO
    taxable_benefits: Decimal = ZERO
    reimbursements: Decimal = ZERO
    taxable_federal: Decimal = ZERO
    taxable_provincial: Decimal = ZERO
    pre_tax_federal: Decimal = ZERO
    pre_tax_provincial: Decimal = ZERO
    pensionable: Decimal = ZERO
    insurable: Decimal = ZERO
    qpip_insurable: Decimal = ZERO
    vacationable: Decimal = ZERO
    warnings: list[str] = field(default_factory=list)

    @property
    def quebec(self) -> bool:
        return self.province == QUEBEC

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"province": self.province, "quebec": self.quebec}
        for name in (
            "gross_cash",
            "taxable_benefits",
            "reimbursements",
            "taxable_federal",
            "taxable_provincial",
            "pre_tax_federal",
            "pre_tax_provincial",
            "pensionable",
            "insurable",
            "qpip_insurable",
            "vacationable",
        ):
            out[name] = f"{getattr(self, name):.2f}"
        out["warnings"] = list(self.warnings)
        return out


def _types_by_code(line: PayRunLine) -> dict[str, Any]:
    from .runs import line_run, run_memo

    def look_up() -> dict[str, Any]:
        return {
            t.code: t
            for t in PayItemType.objects.filter(
                organisation_id=line.organisation_id, deleted_at__isnull=True
            )
        }

    run = line_run(line)  # during a calculation: once per run (N-04-T19)
    return run_memo(run, "item_types", look_up) if run is not None else look_up()


def bases_for(line: PayRunLine) -> Bases:
    """The line's bases (module docstring)."""
    bases = Bases(province=line.province or "")
    quebec = bases.quebec
    by_code = _types_by_code(line)
    items = list(line.items.select_related("item_type"))
    treated = [(item, treatment_of(item, by_code)) for item in items]
    cash_paid = any(
        item.kind == PayItemKind.EARNING and Decimal(item.amount) > 0 for item, _t in treated
    )

    def provincial(t: Any) -> bool:
        return bool(t.taxable_quebec if quebec else t.taxable_provincial)

    for item, t in treated:
        amount = Decimal(item.amount)
        kind = item.kind
        if kind == PayItemKind.REIMBURSEMENT:
            bases.reimbursements += amount
            continue
        if kind == PayItemKind.DEDUCTION:
            if t.is_pre_tax:
                if t.taxable_federal:
                    bases.pre_tax_federal += amount
                if provincial(t):
                    bases.pre_tax_provincial += amount
            continue
        if kind == PayItemKind.STATUTORY:
            continue
        taxable = t.taxable_federal or t.taxable_provincial or t.taxable_quebec
        if kind == PayItemKind.EMPLOYER and not taxable:
            continue  # EHT, WCB, employer CPP / EI: the employer's cost, not the employee's
        quebec_only = not (t.taxable_federal or t.taxable_provincial) and t.taxable_quebec
        if quebec_only and not quebec:
            if "payroll.benefit.quebec_only" not in bases.warnings:
                bases.warnings.append("payroll.benefit.quebec_only")
            continue
        if kind == PayItemKind.EARNING:
            bases.gross_cash += amount
        else:  # a non-cash benefit, or a taxable employer contribution
            bases.taxable_benefits += amount
        if t.taxable_federal:
            bases.taxable_federal += amount
        if provincial(t):
            bases.taxable_provincial += amount
        if t.pensionable:
            bases.pensionable += amount
        if _insurable(kind, t, cash_paid):
            bases.insurable += amount
        if quebec and t.qpip_insurable:
            bases.qpip_insurable += amount
        if t.vacationable:
            bases.vacationable += amount
    bases.taxable_federal -= bases.pre_tax_federal
    bases.taxable_provincial -= bases.pre_tax_provincial
    if bases.taxable_benefits > 0 and not cash_paid:
        bases.warnings.append("payroll.benefit.no_cash")
    return bases


def _insurable(kind: str, t: Any, cash_paid: bool) -> bool:
    if kind == PayItemKind.BENEFIT or t.non_cash:
        # Non-cash benefits are never EI-insurable; board and lodging only with cash pay.
        return bool(t.insurable_with_cash_pay and cash_paid)
    return bool(t.insurable)


def record_bases(run: PayRun, line: PayRunLine) -> None:
    """The calculator: store the line's bases (after the pay items, before N-04)."""
    line.bases = bases_for(line).as_dict()
    line.save(update_fields=["bases", "updated_at"])
