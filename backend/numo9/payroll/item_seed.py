"""System pay item types (N-03-T04): seeded in every organisation when it gets Payroll.

``ensure_system_item_types(organisation)`` creates the types below once per organisation (a
seeded type that exists — even archived — is never recreated; a code the organisation already
uses for a type of its own is left to it). It runs when the organisation is first entitled to
the Payroll product (``numo9.entitlements.activation.on_activation("payroll", …)``) and lazily
on first use (the item-type API, the pay-item calculation), so organisations entitled before
N-03 get them too.

Treatment per the CRA (T4130, RC4120) and Revenu Québec rules as GMA knows them; the client's
accountant reviews the treatment table (``docs/payroll/pay-item-treatment.md``, N-03 risks).
System types keep their treatment, calculation and reporting (``LOCKED_ON_SYSTEM``); the name,
GL account, description, order and activity can change. Names and descriptions are translation
keys (``display_name`` shows the French name while the seeded name is unchanged).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

PRODUCT = "payroll"

SYSTEM_TYPES: tuple[dict[str, Any], ...] = (
    {
        "code": "salary",
        "name": _("Regular salary"),
        "category": "earning",
        "sort": 10,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "vacationable": True,
        "calc_method": "fixed",
        "t4_box": "14",
        "rl1_box": "A",
        "description": _("Generated from Job & pay (annual salary ÷ pay periods)."),
    },
    {
        "code": "hourly",
        "name": _("Regular hours"),
        "category": "earning",
        "sort": 11,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "vacationable": True,
        "calc_method": "hours",
        "t4_box": "14",
        "rl1_box": "A",
        "description": _("Generated from Job & pay (hours × hourly rate)."),
    },
    {
        "code": "overtime",
        "name": _("Overtime 1.5×"),
        "category": "earning",
        "sort": 12,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "vacationable": True,
        "calc_method": "hours",
        "multiplier": "1.5",
        "t4_box": "14",
        "rl1_box": "A",
        "description": _("Hours × hourly rate × 1.5."),
    },
    {
        "code": "double_time",
        "name": _("Double time 2×"),
        "category": "earning",
        "sort": 13,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "vacationable": True,
        "calc_method": "hours",
        "multiplier": "2",
        "t4_box": "14",
        "rl1_box": "A",
        "description": _("Hours × hourly rate × 2."),
    },
    {
        "code": "vacation_pay",
        "name": _("Vacation pay"),
        "category": "earning",
        "sort": 14,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "calc_method": "percent",
        "percent_base": "vacationable",
        "t4_box": "14",
        "rl1_box": "A",
        "description": _("Percentage of vacationable earnings (4 % or the employee's rate)."),
    },
    {
        "code": "stat_holiday_pay",
        "name": _("Statutory holiday pay"),
        "category": "earning",
        "sort": 15,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "vacationable": True,
        "calc_method": "fixed",
        "t4_box": "14",
        "rl1_box": "A",
        "description": _("Holiday pay worked out from the statutory holiday rules (N-13)."),
    },
    {
        "code": "commission",
        "name": _("Commission"),
        "category": "earning",
        "sort": 16,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "vacationable": True,
        "calc_method": "fixed",
        "t4_box": "14",
        "t4_code": "42",
        "rl1_box": "M",
        "description": _("Employment commissions: box 14 and code 42."),
    },
    {
        "code": "bonus",
        "name": _("Bonus"),
        "category": "earning",
        "sort": 17,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "calc_method": "fixed",
        "t4_box": "14",
        "rl1_box": "A",
        "description": _("Discretionary bonus (not vacationable)."),
    },
    {
        "code": "retro_pay",
        "name": _("Retroactive pay"),
        "category": "earning",
        "sort": 18,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "vacationable": True,
        "calc_method": "fixed",
        "t4_box": "14",
        "rl1_box": "A",
        "description": _("Pay for an earlier period at a new rate."),
    },
    {
        "code": "rrsp",
        "name": _("RRSP (through payroll)"),
        "category": "pre_tax_deduction",
        "sort": 30,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "calc_method": "fixed",
        "not_reported": True,
        "description": _(
            "Deducted before income tax at source; the RRSP carrier issues the receipt."
        ),
    },
    {
        "code": "union_dues",
        "name": _("Union dues"),
        "category": "pre_tax_deduction",
        "sort": 31,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "calc_method": "fixed",
        "t4_box": "44",
        "rl1_box": "F",
        "description": _("Reduce income tax at source; box 44 and RL-1 box F."),
    },
    {
        "code": "charitable_donations",
        "name": _("Charitable donations"),
        "category": "post_tax_deduction",
        "sort": 32,
        "calc_method": "fixed",
        "t4_box": "46",
        "rl1_box": "N",
        "description": _("Deducted after tax; box 46 and RL-1 box N."),
    },
    {
        "code": "group_term_life",
        "name": _("Group term life insurance"),
        "category": "taxable_benefit",
        "sort": 40,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "qpip_insurable": True,
        "non_cash": True,
        "calc_method": "formula",
        "formula": "group_term_life",
        "t4_box": "14",
        "t4_code": "40",
        "rl1_box": "L",
        "description": _(
            "Employer-paid premiums plus tax, less employee contributions: taxable and "
            "pensionable, not EI-insurable."
        ),
    },
    {
        "code": "automobile",
        "name": _("Automobile standby & operating"),
        "category": "taxable_benefit",
        "sort": 41,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "qpip_insurable": True,
        "non_cash": True,
        "calc_method": "formula",
        "formula": "automobile",
        "t4_box": "14",
        "t4_code": "34",
        "rl1_box": "W",
        "description": _(
            "Standby charge and operating expense benefit (CRA method): code 34, RL-1 box W."
        ),
    },
    {
        "code": "housing",
        "name": _("Board and lodging"),
        "category": "taxable_benefit",
        "sort": 42,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "qpip_insurable": True,
        "non_cash": True,
        "insurable_with_cash_pay": True,
        "calc_method": "formula",
        "formula": "housing",
        "t4_box": "14",
        "t4_code": "30",
        "rl1_box": "V",
        "description": _(
            "Fair market value less rent paid: code 30, RL-1 box V; EI-insurable only when cash "
            "pay is paid in the period."
        ),
    },
    {
        "code": "allowance",
        "name": _("Taxable allowance"),
        "category": "taxable_benefit",
        "sort": 43,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "calc_method": "formula",
        "formula": "allowance",
        "t4_box": "14",
        "t4_code": "40",
        "rl1_box": "L",
        "description": _(
            "Cash allowance (car, meals…): paid with the earnings, code 40, RL-1 box L."
        ),
    },
    {
        "code": "qc_private_health",
        "name": _("Private health plan (Québec)"),
        "category": "taxable_benefit",
        "sort": 44,
        "taxable_quebec": True,
        "pensionable": True,
        "qpip_insurable": True,
        "non_cash": True,
        "calc_method": "fixed",
        "rl1_box": "J",
        "description": _(
            "Employer contributions to a private health plan: taxable in Québec only (RL-1 box "
            "J); not on the T4. QPP / QPIP treatment to be confirmed by the client's accountant."
        ),
    },
    {
        "code": "expense_reimbursement",
        "name": _("Expense reimbursement"),
        "category": "reimbursement",
        "sort": 50,
        "calc_method": "fixed",
        "not_reported": True,
        "description": _("Non-taxable reimbursement of expenses paid with the net pay."),
    },
    {
        "code": "eht",
        "name": _("Employer health tax"),
        "category": "employer_contribution",
        "sort": 60,
        "calc_method": "formula",
        "formula": "eht",
        "not_reported": True,
        "description": _(
            "Provincial employer health tax on remuneration over the annual exemption (rates and "
            "thresholds are data)."
        ),
    },
    {
        "code": "workers_comp",
        "name": _("Workers' compensation (WSIB / WCB)"),
        "category": "employer_contribution",
        "sort": 61,
        "calc_method": "formula",
        "formula": "workers_comp",
        "not_reported": True,
        "description": _(
            "Premium rate × assessable earnings up to the annual maximum (rates are data)."
        ),
    },
    {
        "code": "rrsp_match",
        "name": _("RRSP match (employer)"),
        "category": "employer_contribution",
        "sort": 62,
        "taxable_federal": True,
        "taxable_provincial": True,
        "taxable_quebec": True,
        "pensionable": True,
        "insurable": True,
        "qpip_insurable": True,
        "calc_method": "formula",
        "formula": "rrsp_match",
        "t4_box": "14",
        "t4_code": "40",
        "rl1_box": "L",
        "description": _(
            "Employer contribution to a group RRSP: a taxable benefit (code 40), pensionable and "
            "insurable."
        ),
    },
)
SYSTEM_BY_CODE: dict[str, dict[str, Any]] = {t["code"]: t for t in SYSTEM_TYPES}


def display_name(item_type: Any) -> str:
    """The name in the active language: a system type still carrying its seeded English name is
    translated; any name the organisation typed is shown as typed."""
    from django.utils.translation import override

    seeded = SYSTEM_BY_CODE.get(item_type.code)
    if item_type.is_system and seeded is not None:
        with override("en"):
            english = str(seeded["name"])
        if item_type.name == english:
            return gettext(english)
    return str(item_type.name)


def seed_on_activation(organisation: Any) -> None:
    """The Payroll activation handler (``on_activation``)."""
    ensure_system_item_types(organisation)


def ensure_system_item_types(organisation: Any) -> list[Any]:
    """Create the missing system types of ``organisation`` (module docstring); returns them."""
    from django.utils.translation import override

    from numo9.tenancy.context import org_context

    from .models import PayItemType

    created: list[Any] = []
    with org_context(organisation), transaction.atomic(), override("en"):
        taken = {
            code.lower()
            for code in PayItemType._base_manager.filter(organisation=organisation).values_list(
                "code", flat=True
            )
        }
        for spec in SYSTEM_TYPES:
            if spec["code"] in taken:
                continue
            values = {k: v for k, v in spec.items() if k not in ("name", "description")}
            if "multiplier" in values:
                values["multiplier"] = Decimal(values["multiplier"])
            row = PayItemType(
                organisation=organisation,
                name=str(spec["name"]),
                description=str(spec["description"]),
                **values,
            )
            row.is_system = True
            row.full_clean()
            row.save()
            created.append(row)
            if row.code == "eht":  # its default rate (Ontario, unconfirmed — N-03-T11)
                from .employer import ensure_default_rates

                ensure_default_rates(organisation, row)
    return created
