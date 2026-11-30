"""Loans in the global search (FN-01-T15, A-09).

A loan is found by its **lender or borrower** (the contact's name), its **type** ("vehicle
loan", "line of credit", "shareholder loan"…) and name (words), and — exactly, like an account
code — by its **reference / contract number** (``Doc.code``, also an exact key: typing
"VL-2026-0418" puts the loan first). The subtitle says type, direction, status and reference.
Loans need the Finance product (``finance.loans.read``: shown locked otherwise) and
``finance.loans.view``. A renamed contact re-indexes its loans.
"""

from __future__ import annotations

from typing import Any

from django.db.models.signals import post_save
from django.utils.translation import gettext as _

from numo9.search.registry import Doc, index, register_provider


def loan_document(loan: Any) -> Doc | None:
    from .models import LoanDirection, LoanStatus, LoanType

    org = loan.organisation.public_id
    contact = loan.contact.display_name if loan.contact is not None else ""
    kind = str(LoanType(loan.type).label)
    parts = [
        kind,
        str(_("Lent")) if loan.direction == LoanDirection.LENT else "",
        str(LoanStatus(loan.status).label),
        loan.reference,
        str(_("Archived")) if loan.archived_at is not None else "",
    ]
    return Doc(
        title=loan.label,
        subtitle=" · ".join(p for p in parts if p),
        code=loan.reference,
        body=" ".join(x for x in (contact, kind, loan.name, loan.security_note) if x),
        amount=loan.principal,
        date=loan.first_payment_date or loan.disbursement_date,
        url=f"/o/{org}/finance/loans/{loan.public_id}",
        permission_key="finance.loans.view",
        feature_key="finance.loans.read",
        keys=(loan.reference,) if loan.reference else (),
    )


def _contact_renamed(sender: Any, instance: Any, raw: bool = False, **kwargs: Any) -> None:
    """A contact's loans name it (title and words): re-index them when it changes."""
    if raw:
        return
    from .models import Loan

    for loan in Loan._base_manager.filter(
        organisation_id=instance.organisation_id, contact_id=instance.pk, deleted_at__isnull=True
    ).select_related("contact", "organisation"):
        index(loan)


def register() -> None:
    from numo9.contacts.models import Contact

    from .models import Loan

    register_provider(Loan, loan_document)
    post_save.connect(
        _contact_renamed,
        sender=Contact,
        dispatch_uid="numo9.finance.search.contact_renamed",
        weak=False,
    )
