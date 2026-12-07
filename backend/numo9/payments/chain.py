"""The invoice's chain pay link (D-08-T02): one link per invoice, on every channel.

When an invoice is approved and the organisation's online payments are active
(``intents.payable_gateway``), ``on_invoice_approved`` gives the invoice its **chain link** — an
``InvoicePayLink`` with ``is_chain`` — unless it already has one. The link belongs to the invoice
chain (101, 101-1, 101-2 …), so a revision never makes a new one: every email, reminder, statement
and PDF of every revision carries the same URL, and the pay page (P-02) always charges the current
revision. At most one active chain link per invoice (database constraint); revoking it stops the
URL, regenerating issues a fresh chain link.

**Token.** P-02 stores a pay link's token only as its SHA-256. A chain link's URL must be printed
again for every later email and PDF, so its token is not random: it is a keyed HMAC-SHA256
(``salted_hmac`` of the server ``SECRET_KEY``) of the link's public id, 256 bits, URL-safe. The
database still never holds a usable link (only the hash), and without the server secret no token
can be derived. ``chain_token(link)`` rebuilds it — trying ``SECRET_KEY_FALLBACKS`` too, so a key
rotation doesn't break URLs already sent — and checks it against the stored hash.

- ``chain_link(invoice)`` — the active chain link or ``None``;
- ``issue_chain_link(invoice, user)`` — get or create it (no gateway check);
- ``ensure_chain_link(invoice, user)`` — the link when online payments are active and the invoice
  is posted (approved, sent, partially paid), else ``None``;
- ``chain_url(link)`` — its URL (``/pay/<token>``).
"""

from __future__ import annotations

import base64
import uuid
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils.crypto import salted_hmac

from numo9.tenancy.context import org_context

from .models import InvoicePayLink
from .paylinks import hash_token, pay_url

SALT = "numo9.payments.chain-link"
#: Invoice statuses that can carry a pay link (posted, not void).
POSTED = ("approved", "sent", "partially_paid", "paid")


def _derive(public_id: Any, secret: str | None = None, salt: str = SALT) -> str:
    digest = salted_hmac(salt, str(public_id), secret=secret, algorithm="sha256").digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def derived_token(link: Any, salt: str = SALT) -> str | None:
    """A derived link's token, rebuilt from its public id (current key, then fallbacks) and
    checked against the stored hash."""
    for secret in (settings.SECRET_KEY, *getattr(settings, "SECRET_KEY_FALLBACKS", [])):
        token = _derive(link.public_id, secret, salt)
        if hash_token(token) == link.token_hash:
            return token
    return None


def chain_token(link: InvoicePayLink) -> str | None:
    return derived_token(link)


def chain_url(link: InvoicePayLink) -> str:
    token = chain_token(link)
    return pay_url(token) if token else ""


def chain_link(invoice: Any) -> InvoicePayLink | None:
    with org_context(invoice.organisation):
        found: InvoicePayLink | None = InvoicePayLink.objects.filter(
            invoice=invoice, is_chain=True, revoked_at__isnull=True, deleted_at__isnull=True
        ).first()
        return found


def issue_chain_link(invoice: Any, user: Any = None) -> InvoicePayLink:
    """The invoice's active chain link, created when it has none."""
    existing = chain_link(invoice)
    if existing is not None:
        return existing
    public_id = uuid.uuid4()
    token = _derive(public_id)
    with org_context(invoice.organisation):
        link = InvoicePayLink(
            organisation=invoice.organisation,
            public_id=public_id,
            invoice=invoice,
            revision_id=invoice.current_revision_id,
            token_hash=hash_token(token),
            token_hint=token[-4:],
            is_chain=True,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        try:
            with transaction.atomic():
                link.save()
        except IntegrityError:
            # another request created it at the same moment: one chain link per invoice
            raced = chain_link(invoice)
            if raced is None:
                raise
            return raced
    return link


def ensure_chain_link(invoice: Any, user: Any = None) -> InvoicePayLink | None:
    """The chain link of a posted invoice when online payments are active (module docstring)."""
    from .intents import payable_gateway

    if invoice.status not in POSTED or not invoice.current_revision_id:
        return None
    if payable_gateway(invoice.organisation) is None:
        return None
    return issue_chain_link(invoice, user)


def on_invoice_approved(invoice: Any, user: Any = None) -> None:
    """``sales.posting.APPROVAL_LISTENERS`` entry: the chain link, in the approval's transaction."""
    ensure_chain_link(invoice, user)


def register() -> None:
    from numo9.sales.posting import APPROVAL_LISTENERS

    if on_invoice_approved not in APPROVAL_LISTENERS:
        APPROVAL_LISTENERS.append(on_invoice_approved)


#: Invoice statuses whose emails and PDFs carry the pay link: posted and not settled.
OPEN = ("approved", "sent", "partially_paid")


def invoice_pay_url(invoice: Any) -> str:
    """The URL the invoice's emails and PDF print (D-08-T03, T04): its chain link when the invoice
    is open with something owing, online payments are active and the pay link is included
    (``preferences.include_pay_link``, T06), else ``""`` (no Pay now block, no PDF box)."""
    from numo9.sales.current import open_balance

    from .preferences import include_pay_link

    if invoice.status not in OPEN or not invoice.current_revision_id:
        return ""
    if not include_pay_link(invoice):  # D-08-T06: invoice → contact → organisation
        return ""
    with org_context(invoice.organisation):
        if open_balance(invoice) <= 0:
            return ""
        if chain_link(invoice) is None and was_revoked(invoice):
            return ""  # revoked on purpose: only "Issue a new link" (T08) brings one back
        link = ensure_chain_link(invoice)
        return chain_url(link) if link is not None else ""


def was_revoked(invoice: Any) -> bool:
    """The invoice's chain link was revoked (and none issued since)."""
    with org_context(invoice.organisation):
        return InvoicePayLink.objects.filter(
            invoice=invoice, is_chain=True, revoked_at__isnull=False, deleted_at__isnull=True
        ).exists()
