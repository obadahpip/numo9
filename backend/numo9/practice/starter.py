"""The starter set of practice services (O-01-T09): five Canadian services, one click.

``add_starter_set(practice, user=None, language=None)`` adds the services below that the practice
doesn't have yet — matched by ``seed_key``, so running it again creates nothing (a starter service
the practice deleted or archived is not brought back either). Names, descriptions, categories and
checklist labels are gettext messages (``en-CA`` source, ``fr-CA`` translation) written in the
chosen language at the time — after that they are the practice's own text to edit. Prices are
sample prices to be edited; the tax code is the billing organisation's home-province sales code
(``sales.ON.standard``…) when it is GST/HST-registered, otherwise ``sales.out_of_scope``
(``catalogue.check_tax_code``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import practice_context
from numo9.tenancy.models import Practice

from . import catalogue
from .models import BillingType, Service, ServiceCategory
from .settings import billing_organisation


@dataclass(frozen=True)
class Starter:
    key: str
    name: Any
    description: Any
    category: Any
    billing_type: str
    price: str
    unit_label: Any = ""
    deliverables: tuple[tuple[str, Any, str, int | None], ...] = field(default=())


STARTER_SET: tuple[Starter, ...] = (
    Starter(
        "monthly_bookkeeping",
        _("Monthly bookkeeping"),
        _("Bank and card transactions coded and reconciled every month."),
        _("Bookkeeping"),
        BillingType.MONTHLY,
        "300.00",
        deliverables=(
            ("statements", _("Bank and card statements for the month"), "document", 3),
            ("reconcile", _("Code and reconcile the month"), "task", 10),
            ("review", _("Reviewer sign-off"), "review", 12),
        ),
    ),
    Starter(
        "gst_hst_return",
        _("GST/HST return"),
        _("GST/HST return prepared from your books and filed with the CRA."),
        _("Tax filings"),
        BillingType.QUARTERLY,
        "150.00",
        deliverables=(
            ("sales_purchases", _("Confirm the period's sales and purchases"), "document", 5),
            ("prepare", _("Prepare the GST/HST return"), "task", 15),
            ("review", _("Reviewer sign-off before filing"), "review", 20),
        ),
    ),
    Starter(
        "t2_year_end",
        _("T2 year-end package"),
        _("Year-end financial statements and the T2 corporation income tax return."),
        _("Year-end"),
        BillingType.ONE_OFF,
        "1500.00",
        deliverables=(
            ("year_end_docs", _("Year-end documents (bank, loans, assets)"), "document", 14),
            ("adjustments", _("Year-end adjustments and financial statements"), "task", 45),
            ("t2", _("Prepare the T2 return and schedules"), "task", 60),
            ("review", _("Partner review and client approval"), "review", 75),
        ),
    ),
    Starter(
        "payroll_run",
        _("Payroll run"),
        _("Pay run processed with source deductions, stubs and remittance."),
        _("Payroll"),
        BillingType.PER_UNIT,
        "10.00",
        unit_label=_("employee"),
        deliverables=(
            ("hours", _("Hours and changes for the pay period"), "document", 1),
            ("run", _("Process the pay run"), "task", 2),
        ),
    ),
    Starter(
        "t4_t4a_slips",
        _("T4 / T4A slips"),
        _("T4 and T4A slips and summaries prepared and filed for the year."),
        _("Payroll"),
        BillingType.PER_UNIT,
        "20.00",
        unit_label=_("slip"),
        deliverables=(
            ("contractors", _("Contractor payments for T4A slips"), "document", 7),
            ("slips", _("Prepare and file the slips"), "task", 20),
        ),
    ),
)


def _tax_key(practice: Practice) -> str:
    from numo9.tax.defaults import home_province

    organisation = billing_organisation(practice)
    province = home_province(organisation) if organisation is not None else ""
    key = f"sales.{province}.standard" if province else catalogue.OUT_OF_SCOPE
    try:
        return catalogue.check_tax_code(practice, key).key
    except ValidationError:
        return catalogue.OUT_OF_SCOPE


def _category(practice: Practice, name: str) -> ServiceCategory:
    with practice_context(practice):
        found: ServiceCategory | None = ServiceCategory.objects.filter(
            name__iexact=name, deleted_at__isnull=True
        ).first()
        if found is not None:
            return found
        row = ServiceCategory(practice=practice, name=name)
        row.save()
        return row


@transaction.atomic
def add_starter_set(
    practice: Practice, *, user: Any = None, language: str | None = None
) -> list[Service]:
    """Add the starter services the practice doesn't have yet; returns the ones created."""
    have = set(
        Service._base_manager.filter(practice=practice)
        .exclude(seed_key="")
        .values_list("seed_key", flat=True)
    )
    created: list[Service] = []
    tax_key = _tax_key(practice)
    with translation.override(language or translation.get_language() or "en-ca"):
        for item in STARTER_SET:
            if item.key in have:
                continue
            saved = catalogue.create_service(
                practice,
                user=user,
                price=item.price,
                name=str(item.name),
                code=catalogue.suggest_code(practice),
                description=str(item.description),
                category=_category(practice, str(item.category)),
                billing_type=item.billing_type,
                unit_label=str(item.unit_label),
                default_tax_code=tax_key,
                deliverables=[
                    {"key": key, "label": str(label), "kind": kind, "due_offset_days": days}
                    for key, label, kind, days in item.deliverables
                ],
                seed_key=item.key,
            )
            created.append(saved.service)
    return created
