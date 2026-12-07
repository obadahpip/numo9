"""D-08-T02 — the chain pay link is created on invoice approval when online payments are active.
Acceptance: one link per chain.

Covers: approving an invoice of a connected organisation creates exactly one chain link (stored as
a hash only — the token is in no column — and rebuildable from the server secret); approving
again / ensuring again / revising the invoice (101 → 101-1 → 101-2) keeps that one link and URL,
which resolves to the current revision; without an active gateway (none, restricted) nothing is
created; the database refuses a second active chain link; regenerating revokes it and issues a new
chain link; a rotated SECRET_KEY still rebuilds URLs already sent (fallbacks).
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from django.test import override_settings

from numo9.payments.chain import (
    chain_link,
    chain_token,
    chain_url,
    ensure_chain_link,
    issue_chain_link,
)
from numo9.payments.models import InvoicePayLink
from numo9.payments.onboarding import apply_account
from numo9.payments.paylinks import hash_token, regenerate
from numo9.payments.resolver import resolve
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.paylink_helpers import invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    return invoice_books()


def chains(invoice: Any) -> list[InvoicePayLink]:
    with org_context(invoice.organisation):
        return list(InvoicePayLink.objects.filter(invoice=invoice, is_chain=True))


def test_approval_creates_one_chain_link_kept_across_revisions(books: dict[str, Any]) -> None:
    invoice = books["invoice"]
    [link] = chains(invoice)
    token = chain_token(link)
    assert token is not None and len(token) >= 43
    # only the hash is stored
    assert link.token_hash == hash_token(token) and link.token_hint == token[-4:]
    with org_context(books["org"]):
        stored = InvoicePayLink.objects.filter(pk=link.pk).values()[0]
    assert all(token not in str(value) for value in stored.values())
    url = chain_url(link)
    assert url.endswith(f"/pay/{token}")
    assert resolve(token).payable and resolve(token).balance == D("1130.00")
    # ensure again, then two revisions: the same single link
    assert ensure_chain_link(invoice) == link and issue_chain_link(invoice) == link
    revise_to(books)
    revise_to(books, "8", "Eight hours")
    assert chains(invoice) == [link] and chain_url(chain_link(invoice)) == url  # type: ignore[arg-type]
    state = resolve(token)
    assert state.revision.revision == 2 and state.balance == D("904.00")
    assert state.superseded_from is not None and state.superseded_from.revision == 0


def test_no_chain_link_without_active_gateway(books: dict[str, Any]) -> None:
    gateway = books["gateway"]
    apply_account(
        gateway, FakeConnectGateway.set_account("account_restricted", gateway.stripe_account_id)
    )
    second = approve(draft(books, [("1", "50.00", "sales.ON.standard")]), books["owner"])
    assert chains(second) == [] and ensure_chain_link(second) is None
    # a draft never gets one
    fourth = draft(books, [("1", "10.00", "sales.ON.standard")])
    assert ensure_chain_link(fourth) is None


def test_no_chain_link_after_disconnect(books: dict[str, Any]) -> None:
    from numo9.payments.disconnect import disconnect

    disconnect(books["gateway"], books["owner"])
    other = approve(draft(books, [("1", "75.00", "sales.ON.standard")]), books["owner"])
    assert chains(other) == []


def test_database_refuses_a_second_active_chain_link(books: dict[str, Any]) -> None:
    invoice = books["invoice"]
    [link] = chains(invoice)
    with org_context(books["org"]), pytest.raises(IntegrityError), transaction.atomic():
        InvoicePayLink.objects.create(
            organisation=books["org"],
            invoice=invoice,
            token_hash="a" * 64,
            is_chain=True,
        )
    # ordinary (non-chain) links are unaffected
    with org_context(books["org"]):
        InvoicePayLink.objects.create(
            organisation=books["org"], invoice=invoice, token_hash="b" * 64
        )
    fresh, token = regenerate(link)
    link.refresh_from_db()
    assert link.revoked_at is not None and fresh.is_chain and fresh.pk != link.pk
    assert token == chain_token(fresh) and resolve(token).payable
    assert resolve(chain_token(link) or "").state == "revoked"
    assert chain_link(invoice) == fresh


def test_rotated_secret_key_still_rebuilds_sent_urls(books: dict[str, Any]) -> None:
    from django.conf import settings

    [link] = chains(books["invoice"])
    before = chain_url(link)
    rotated = {"SECRET_KEY": "rotated-key", "SECRET_KEY_FALLBACKS": [settings.SECRET_KEY]}
    with override_settings(**rotated):
        assert chain_url(link) == before
    with override_settings(**{"SECRET_KEY": "unrelated-key", "SECRET_KEY_FALLBACKS": []}):
        assert chain_token(link) is None and chain_url(link) == ""
