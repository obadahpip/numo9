"""Billing an engagement (O-02-T10): one invoice in the practice's billing organisation.

``bill(engagement, user)`` — a ``completed`` engagement (the state machine refuses any other with
409 and the reason) of a practice with a billing organisation (``practice.engagement.
no_billing_org``) becomes a **draft invoice** in that organisation's books (D-03a): customer = the
client organisation (a contact found by name or created as a customer), one line per engagement
line with the snapshot description, quantity, unit price and tax code (the version in force on
the invoice date, G-01), the first revenue account; the server's figures (``recalculate``). The
engagement keeps the invoice's id and moves to ``billed`` (``via="billing"``). A second bill is
refused (``practice.engagement.already_billed``) — under a row lock, so a double click bills once.
The invoice is approved and sent from Sales like any other.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from . import catalogue, states
from .models import Engagement, EngagementLine, EngagementStatus
from .settings import billing_organisation


def _customer(books: Any, organisation: Any) -> Any:
    from numo9.contacts.models import Contact

    found = Contact.objects.filter(display_name=organisation.name, deleted_at__isnull=True).first()
    if found is not None:
        if "customer" not in (found.roles or []):
            found.roles = [*found.roles, "customer"]
            found.save()
        return found
    contact = Contact(organisation=books, display_name=organisation.name, roles=["customer"])
    contact.save()
    return contact


def _revenue_account() -> Any:
    from numo9.ledger.models import Account

    account = (
        Account.objects.filter(subtype="revenue", deleted_at__isnull=True).order_by("code").first()
    )
    if account is None:
        raise ValidationError(
            _("The billing organisation has no revenue account: set up its chart of accounts."),
            code="practice.engagement.no_revenue_account",
        )
    return account


@transaction.atomic
def bill(engagement: Engagement, *, user: Any = None) -> Any:
    from numo9.sales.models import Invoice, InvoiceLine
    from numo9.sales.posting import recalculate
    from numo9.tax.resolver import code_for

    locked = Engagement._base_manager.select_for_update().get(pk=engagement.pk)
    if locked.invoice_id is not None:
        raise ValidationError(
            _("%(number)s was already billed on invoice %(invoice)s.")
            % {"number": locked.number, "invoice": locked.invoice_number or locked.invoice_id},
            code="practice.engagement.already_billed",
        )
    states.check(locked, EngagementStatus.BILLED, via="billing")
    books = billing_organisation(locked.practice)
    if books is None:
        raise ValidationError(
            _("Choose the practice's billing organisation before billing engagements."),
            code="practice.engagement.no_billing_org",
        )
    day = catalogue.today()
    lines = list(EngagementLine.objects.for_practice(locked.practice_id).filter(engagement=locked))
    with org_context(books):
        account = _revenue_account()
        invoice = Invoice(
            organisation=books,
            contact=_customer(books, locked.organisation),
            date=day,
            reference=f"{locked.number} {locked.title}"[:255],
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        invoice.save()
        for position, line in enumerate(lines):
            InvoiceLine(
                organisation=books,
                document=invoice,
                position=position,
                description=line.description,
                quantity=line.quantity,
                unit_price=line.unit_price,
                account=account,
                tax_code=code_for(line.tax_code, "sales", day, books),
            ).save()
        invoice = recalculate(invoice)
    locked.invoice_id = invoice.public_id
    locked.invoice_number = invoice.number
    locked.billed_at = timezone.now()
    locked.save(update_fields=["invoice_id", "invoice_number", "billed_at", "updated_at"])
    states.transition(
        locked,
        EngagementStatus.BILLED,
        user=user,
        via="billing",
        meta={"invoice": str(invoice.public_id)},
    )
    engagement.refresh_from_db()
    return invoice
