"""The original document request templates (O-03-T04): Year-end, GST/HST quarter, Payroll
onboarding and New client.

``seed_templates(practice, user=None, language=None)`` adds the templates the practice doesn't
have yet — matched by ``seed_key`` (a database constraint keeps one per practice), so running it
again creates nothing, and a template the practice deleted or archived is not brought back. The
wording is Numo9's own (gettext messages: ``en-CA`` source, ``fr-CA`` translation); each item keeps
its English **and** French label so the client reads the checklist in their own language, and the
template's name and description are written in the chosen language. After seeding they are the
practice's own text.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.models import Practice

from .models import DocumentRequestTemplate, DocumentRequestTemplateItem


@dataclass(frozen=True)
class Original:
    key: str
    name: Any
    description: Any
    #: (label, required, due offset in days)
    items: tuple[tuple[Any, bool, int | None], ...]


ORIGINALS: tuple[Original, ...] = (
    Original(
        "year_end",
        _("Year-end"),
        _("What we need from you to close the year and prepare the corporate tax return."),
        (
            (_("Bank statements for the last month of the year (every account)"), True, 14),
            (_("Credit card statements for the last month of the year"), True, 14),
            (_("Loan, line of credit and lease statements at year-end"), True, 14),
            (_("Shareholder loan and dividend details for the year"), True, 21),
            (_("Invoices for equipment or vehicles bought or sold this year"), False, 21),
            (_("Inventory count at year-end (if you keep stock)"), False, 21),
            (_("Letters or notices from the CRA received this year"), False, 21),
        ),
    ),
    Original(
        "gst_hst_quarter",
        _("GST/HST quarter"),
        _("Documents for the quarter's GST/HST return."),
        (
            (_("Bank and credit card statements for the quarter"), True, 5),
            (_("Sales invoices or a sales summary for the quarter"), True, 5),
            (_("Purchase receipts and bills showing the GST/HST paid"), True, 5),
            (_("Notes on unusual sales or purchases (exports, exempt sales)"), False, 5),
        ),
    ),
    Original(
        "payroll_onboarding",
        _("Payroll onboarding"),
        _("What we need to start running your payroll."),
        (
            (_("Employee list with start dates, pay rates and pay frequency"), True, 3),
            (_("Federal and provincial TD1 forms for each employee"), True, 3),
            (_("Direct deposit form or void cheque for each employee"), True, 3),
            (_("CRA confirmation of your payroll program account (RP)"), True, 3),
            (_("Last pay stubs and year-to-date totals from your previous payroll"), False, 7),
        ),
    ),
    Original(
        "new_client",
        _("New client"),
        _("Getting to know your business: records we need when we start working together."),
        (
            (_("Articles of incorporation and the latest annual return"), True, 7),
            (_("CRA letter confirming your Business Number"), True, 7),
            (_("Photo ID of the signing officer"), True, 7),
            (_("Bank and credit card statements since your last year-end"), True, 14),
            (_("Last year's financial statements and tax return"), False, 14),
        ),
    ),
)


def _in(language: str, message: Any) -> str:
    with translation.override(language):
        return str(message)


@transaction.atomic
def seed_templates(
    practice: Practice, *, user: Any = None, language: str | None = None
) -> list[DocumentRequestTemplate]:
    """Add the original templates the practice doesn't have yet; returns the ones created."""
    have = set(
        DocumentRequestTemplate._base_manager.filter(practice=practice)
        .exclude(seed_key="")
        .values_list("seed_key", flat=True)
    )
    language = language or translation.get_language() or "en-ca"
    created: list[DocumentRequestTemplate] = []
    for original in ORIGINALS:
        if original.key in have:
            continue
        template = DocumentRequestTemplate(
            practice=practice,
            name=_in(language, original.name),
            description=_in(language, original.description),
            seed_key=original.key,
            created_by=user,
        )
        template.save()
        for position, (label, required, offset) in enumerate(original.items, start=1):
            DocumentRequestTemplateItem(
                practice=practice,
                template=template,
                position=position,
                label=_in("en-ca", label),
                label_fr=_in("fr-ca", label),
                required=required,
                due_offset_days=offset,
                created_by=user,
            ).save()
        created.append(template)
    return created
