"""Invoice pay links (P-02-T02): issue, find (by token hash only), revoke, regenerate.

``issue_link(invoice, user, expires_at=None, allow_partial=False)`` → ``(link, token)``: a random
URL-safe token of 32 bytes (256 bits) from ``secrets``; only its SHA-256 is stored, the token is
returned once (to build the URL — ``pay_url(token)``) and never again. ``find_link(token)`` hashes
the token and looks the row up by hash; anything else (a guessed or truncated token) finds
nothing. ``revoke_link(link)`` — the link stops working (the page says it expired);
``regenerate(link, user)`` — revoke and issue a new link with the same settings.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import secrets
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context

from .models import InvoicePayLink

TOKEN_BYTES = 32


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def pay_url(token: str) -> str:
    return f"{settings.FRONTEND_URL}/pay/{token}"


def issue_link(
    invoice: Any,
    user: Any = None,
    *,
    expires_at: dt.datetime | None = None,
    allow_partial: bool = False,
) -> tuple[InvoicePayLink, str]:
    token = secrets.token_urlsafe(TOKEN_BYTES)
    with org_context(invoice.organisation):
        link = InvoicePayLink(
            organisation=invoice.organisation,
            invoice=invoice,
            revision_id=invoice.current_revision_id,
            token_hash=hash_token(token),
            token_hint=token[-4:],
            expires_at=expires_at,
            allow_partial=allow_partial,
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        link.save()
    return link, token


def find_link(token: str) -> InvoicePayLink | None:
    if not token or len(token) < 20 or len(token) > 100:
        return None
    link: InvoicePayLink | None = (
        InvoicePayLink._base_manager.select_related("organisation")
        .filter(token_hash=hash_token(token), deleted_at__isnull=True)
        .first()
    )
    return link


def revoke_link(link: InvoicePayLink) -> InvoicePayLink:
    InvoicePayLink._base_manager.filter(pk=link.pk, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )
    link.refresh_from_db()
    return link


def regenerate(link: InvoicePayLink, user: Any = None) -> tuple[InvoicePayLink, str]:
    """Revoke and issue a new link with the same settings; a chain link (D-08-T02) is replaced by a
    new chain link (its token derived again, so later emails and PDFs print the new URL)."""
    with transaction.atomic():
        revoke_link(link)
        if link.is_chain:
            from .chain import chain_token, issue_chain_link

            fresh = issue_chain_link(link.invoice, user)
            return fresh, chain_token(fresh) or ""
        return issue_link(
            link.invoice, user, expires_at=link.expires_at, allow_partial=link.allow_partial
        )
