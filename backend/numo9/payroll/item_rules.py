"""Treatment rules of a pay item type (N-03-T05): flag combinations that make sense, and a slip
box or code for everything taxable.

``treatment_errors(item_type)`` → ``[(field, message, code, params)]``; ``PayItemType.clean``
refuses with them. Each message names the cause and the fix (phase plan §3.5):

- **reimbursement** — never taxable, pensionable, insurable, vacationable or non-cash
  (``payroll.item_type.reimbursement_taxed``) and never on a slip
  (``payroll.item_type.reimbursement_reported``);
- **non-cash** — only a taxable benefit is a benefit in kind
  (``payroll.item_type.non_cash_category``); a non-cash benefit is not EI-insurable
  (``payroll.item_type.non_cash_insurable``); "insurable when cash pay is paid" (board and
  lodging) only for a non-cash benefit (``payroll.item_type.cash_pay_rule``);
- **deductions** — never pensionable, insurable, QPIP-insurable or vacationable
  (``payroll.item_type.deduction_flags``); a pre-tax deduction reduces at least one income-tax
  base (``payroll.item_type.pre_tax_reduces``); a post-tax deduction reduces none
  (``payroll.item_type.post_tax_flags``);
- **employer contributions** — never vacationable (``payroll.item_type.employer_vacationable``);
- **reporting** — taxable federally or provincially ⇒ a T4 box or other-information code;
  taxable in Québec ⇒ an RL-1 box (``payroll.item_type.unreported``); a taxable benefit taxed
  federally needs its other-information code (30, 34, 40 …: ``payroll.item_type.benefit_code``);
  otherwise a box **or** "not reported", chosen explicitly (``payroll.item_type.reporting``);
  boxes and codes must exist in the reference table for their slip
  (``payroll.item_type.unknown_box``);
- **formula** — each handler belongs to categories (the automobile calculator to a taxable
  benefit, EHT to an employer contribution…: ``payroll.item_type.formula_category``);
- **system types** keep their treatment, calculation and reporting
  (``payroll.item_type.system_locked``); **base type** — another live type of the same
  organisation (``payroll.item_type.base_type``).
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

from .item_models import (
    DEDUCTION_CATEGORIES,
    LOCKED_ON_SYSTEM,
    BoxKind,
    Formula,
    PayItemCategory,
    SlipType,
)

C = PayItemCategory
Error = tuple[str, Any, str, dict[str, Any]]

#: formula → the categories it may be used with.
FORMULA_CATEGORIES: dict[str, frozenset[str]] = {
    Formula.AUTOMOBILE: frozenset({C.TAXABLE_BENEFIT}),
    Formula.GROUP_TERM_LIFE: frozenset({C.TAXABLE_BENEFIT}),
    Formula.HOUSING: frozenset({C.TAXABLE_BENEFIT}),
    Formula.ALLOWANCE: frozenset({C.TAXABLE_BENEFIT, C.REIMBURSEMENT}),
    Formula.EHT: frozenset({C.EMPLOYER_CONTRIBUTION}),
    Formula.WORKERS_COMP: frozenset({C.EMPLOYER_CONTRIBUTION}),
    Formula.RRSP_MATCH: frozenset({C.EMPLOYER_CONTRIBUTION}),
}

TAX_FLAGS = ("taxable_federal", "taxable_provincial", "taxable_quebec")
EARNING_BASE_FLAGS = ("pensionable", "insurable", "qpip_insurable", "vacationable")
#: (field, slip, kind) of each reporting field.
BOX_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("t4_box", SlipType.T4, BoxKind.BOX),
    ("t4_code", SlipType.T4, BoxKind.CODE),
    ("t4a_box", SlipType.T4A, BoxKind.BOX),
    ("rl1_box", SlipType.RL1, BoxKind.BOX),
)


def _on(item_type: Any, *flags: str) -> list[str]:
    return [flag for flag in flags if getattr(item_type, flag)]


def _label(category: str) -> str:
    return str(C(category).label).lower() if category in C.values else category


def treatment_errors(item_type: Any) -> list[Error]:
    """Every rule ``item_type`` breaks (module docstring)."""
    errors: list[Error] = []

    def refuse(field: str, message: Any, code: str, **params: Any) -> None:
        errors.append((field, message, code, params))

    t = item_type
    category = t.category
    reported = bool(t.t4_box or t.t4_code or t.t4a_box or t.rl1_box)

    if category == C.REIMBURSEMENT:
        if _on(t, *TAX_FLAGS, *EARNING_BASE_FLAGS, "non_cash", "insurable_with_cash_pay"):
            refuse(
                "category",
                _(
                    "A reimbursement isn't income: untick the taxable, pensionable, insurable and "
                    "vacationable boxes, or choose another category."
                ),
                "payroll.item_type.reimbursement_taxed",
            )
        if reported:
            refuse(
                "not_reported",
                _("A non-taxable reimbursement isn't reported on a slip: clear the boxes."),
                "payroll.item_type.reimbursement_reported",
            )
    if t.non_cash and category != C.TAXABLE_BENEFIT:
        refuse(
            "non_cash",
            _("Only a taxable benefit can be non-cash (a benefit in kind)."),
            "payroll.item_type.non_cash_category",
        )
    if t.non_cash and t.insurable:
        refuse(
            "insurable",
            _(
                "A non-cash taxable benefit isn't insurable for EI. Untick EI insurable (only "
                "cash benefits are insurable)."
            ),
            "payroll.item_type.non_cash_insurable",
        )
    if t.insurable_with_cash_pay and not t.non_cash:
        refuse(
            "insurable_with_cash_pay",
            _(
                "“EI insurable when cash pay is paid” is for a non-cash benefit such as board and "
                "lodging. Tick Non-cash, or untick it."
            ),
            "payroll.item_type.cash_pay_rule",
        )
    if category in DEDUCTION_CATEGORIES:
        flags = _on(t, *EARNING_BASE_FLAGS)
        if flags:
            refuse(
                "category",
                _(
                    "A deduction isn't pensionable, insurable or vacationable earnings: untick "
                    "those boxes."
                ),
                "payroll.item_type.deduction_flags",
            )
        if category == C.PRE_TAX_DEDUCTION and not _on(t, *TAX_FLAGS):
            refuse(
                "category",
                _(
                    "A pre-tax deduction reduces income tax: tick the taxes it is deducted from "
                    "(federal, provincial, Québec), or make it a post-tax deduction."
                ),
                "payroll.item_type.pre_tax_reduces",
            )
        if category == C.POST_TAX_DEDUCTION and _on(t, *TAX_FLAGS):
            refuse(
                "category",
                _(
                    "A post-tax deduction doesn't reduce income tax: untick the taxable boxes, or "
                    "make it a pre-tax deduction."
                ),
                "payroll.item_type.post_tax_flags",
            )
    if category == C.EMPLOYER_CONTRIBUTION and t.vacationable:
        refuse(
            "vacationable",
            _("An employer contribution doesn't earn vacation pay: untick Vacationable."),
            "payroll.item_type.employer_vacationable",
        )

    # Reporting: everything taxable lands on a slip; the rest says "not reported" explicitly.
    adds_to_tax = category not in DEDUCTION_CATEGORIES and category != C.REIMBURSEMENT
    federal = adds_to_tax and bool(_on(t, "taxable_federal", "taxable_provincial"))
    quebec = adds_to_tax and t.taxable_quebec
    if federal and not (t.t4_box or t.t4_code or t.t4a_box):
        refuse(
            "t4_code",
            _(
                "A taxable %(category)s must be reported: choose a T4 box or other-information "
                "code."
            ),
            "payroll.item_type.unreported",
            category=_label(category),
        )
    elif federal and category == C.TAXABLE_BENEFIT and not t.t4_code:
        refuse(
            "t4_code",
            _(
                "A taxable benefit is reported in box 14 with its other-information code (30, "
                "34, 40 …): choose the code."
            ),
            "payroll.item_type.benefit_code",
        )
    if quebec and not t.rl1_box:
        refuse(
            "rl1_box",
            _("Taxable in Québec: choose the RL-1 box (A, L, V, W …)."),
            "payroll.item_type.unreported",
            category=_label(category),
        )
    if not (reported or t.not_reported or federal or quebec) and category != C.REIMBURSEMENT:
        refuse(
            "not_reported",
            _("Choose the slip box or code, or mark the item as not reported on a slip."),
            "payroll.item_type.reporting",
        )
    errors.extend(_unknown_boxes(t))
    if t.formula and category not in FORMULA_CATEGORIES.get(t.formula, frozenset()):
        refuse(
            "formula",
            _("The %(formula)s formula can't be used for a %(category)s."),
            "payroll.item_type.formula_category",
            formula=str(Formula(t.formula).label).lower() if t.formula in Formula.values else "",
            category=_label(category),
        )
    errors.extend(_base_type(t))
    errors.extend(_system_lock(t))
    return errors


def _unknown_boxes(t: Any) -> list[Error]:
    from .box_codes import find

    errors: list[Error] = []
    for field, slip, kind in BOX_FIELDS:
        code = getattr(t, field)
        if not code:
            continue
        row = find(slip, code)
        if row is None or row.kind != kind:
            errors.append(
                (
                    field,
                    _("%(slip)s has no %(kind)s %(code)s. Choose one from the list."),
                    "payroll.item_type.unknown_box",
                    {
                        "slip": str(SlipType(slip).label),
                        "kind": str(BoxKind(kind).label).lower(),
                        "code": code,
                    },
                )
            )
    return errors


def _base_type(t: Any) -> list[Error]:
    base = t.base_type if t.base_type_id else None
    if base is None:
        return []
    if base.organisation_id != t.organisation_id or base.deleted_at is not None:
        return [
            (
                "base_type",
                _("Choose a pay item type of this organisation that isn't archived."),
                "payroll.item_type.base_type",
                {},
            )
        ]
    return []


def _system_lock(t: Any) -> list[Error]:
    if not t.pk or not t.is_system:
        return []
    from .item_models import PayItemType

    saved = PayItemType._base_manager.filter(pk=t.pk).values(*LOCKED_ON_SYSTEM).first()
    if saved is None:
        return []
    changed = [f for f in LOCKED_ON_SYSTEM if saved[f] != getattr(t, f)]
    if not changed:
        return []
    return [
        (
            changed[0],
            _(
                "%(name)s is a system type: its treatment, calculation and slip boxes can't "
                "change. Create a type of your own instead."
            ),
            "payroll.item_type.system_locked",
            {"name": t.name},
        )
    ]
