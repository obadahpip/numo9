"""P-02-T02 — ``InvoicePayLink``: tokens stored hashed. Acceptance: a link is looked up by its
token's hash only.

Covers: issuing returns a 256-bit URL-safe token once; the row keeps only its SHA-256 (64 hex
chars) and the last 4 characters as a hint — the token itself is in no column; ``find_link`` hashes
the token and finds the row, a wrong / truncated / extended token finds nothing; the hash is unique
and checked by the database; the link records the invoice chain and the revision current when
issued, the expiry and partial setting; revoke and regenerate (the old token stops matching an
active link, the new one has the same settings); the migration is applied.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import override_settings
from django.utils import timezone

from numo9.payments.models import InvoicePayLink
from numo9.payments.paylinks import (
    find_link,
    hash_token,
    issue_link,
    pay_url,
    regenerate,
    revoke_link,
)
from numo9.tenancy.context import org_context
from tests.paylink_helpers import invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    return invoice_books()


def test_the_migration_is_applied() -> None:
    executor = MigrationExecutor(connection)
    assert ("payments", "0007_invoice_pay_link") in executor.loader.applied_migrations


def test_tokens_are_stored_hashed_and_found_by_hash_only(books: dict[str, Any]) -> None:
    invoice = books["invoice"]
    expiry = timezone.now() + dt.timedelta(days=30)
    link, token = issue_link(invoice, books["owner"], expires_at=expiry, allow_partial=True)
    assert len(token) >= 43  # 32 random bytes, URL-safe base64 (256 bits ≥ 128)
    assert link.token_hash == hash_token(token) and len(link.token_hash) == 64
    assert link.token_hint == token[-4:]
    with connection.cursor() as cursor:
        cursor.execute("SELECT * FROM payments_invoicepaylink WHERE id = %s", [link.pk])
        row = cursor.fetchone()
    assert all(token not in str(value) for value in row)  # the token is in no column
    assert (link.invoice, link.revision, link.allow_partial, link.expires_at) == (
        invoice,
        invoice.current_revision,
        True,
        expiry,
    )
    assert find_link(token) == link
    for wrong in (token[:-1], token + "x", token.upper(), "", link.token_hash):
        assert find_link(wrong) is None
    assert pay_url(token).endswith(f"/pay/{token}")


def test_the_hash_is_unique_and_well_formed(books: dict[str, Any]) -> None:
    link, _token = issue_link(books["invoice"])
    with org_context(books["org"]):
        for bad in (link.token_hash, "not-a-hash"):
            with pytest.raises(IntegrityError), transaction.atomic():
                InvoicePayLink.objects.create(
                    organisation=books["org"], invoice=books["invoice"], token_hash=bad
                )


def test_revoke_and_regenerate(books: dict[str, Any]) -> None:
    link, token = issue_link(books["invoice"], allow_partial=True)
    revoked = revoke_link(link)
    assert revoked.is_revoked and find_link(token) == revoked  # found, but revoked (T03 says so)
    first_revoked_at = revoked.revoked_at
    assert revoke_link(revoked).revoked_at == first_revoked_at  # revoking twice keeps the time
    fresh, new_token = regenerate(revoked, books["owner"])
    assert fresh.pk != link.pk and fresh.allow_partial and not fresh.is_revoked
    assert find_link(new_token) == fresh and new_token != token
    expiring, _t = issue_link(books["invoice"], expires_at=timezone.now() - dt.timedelta(seconds=1))
    assert expiring.is_expired() and not fresh.is_expired()
