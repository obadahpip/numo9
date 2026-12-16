"""Y-02-T16/T17 — what the mobile invoice editor and its approve & send sheet use:

- the tax preview chain of the editor (the web editor's own): ``POST tax/resolve`` (G-02 place of
  supply) picks the line's code for an Ontario customer, ``POST documents/sales/calculate`` shows
  it as HST 13 % on the totals;
- ``POST invoices`` with an ``Idempotency-Key`` (the send queue's ``invoice-draft`` job retries
  with the same key): one draft for a double send, the replay marked ``Idempotent-Replayed``,
  the same key for another body → 422, a refused body frees the key; without the header the
  create is unchanged;
- approve & send: ``POST invoices/<id>/approve`` posts a balanced journal (Dr AR = Cr revenue +
  Cr HST) and the invoice counts in the list's Awaiting payment tab; ``GET …/email`` gives the
  sheet's recipient and language, ``POST …/email`` sends it (status Sent, still awaiting
  payment)."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any
from unittest import mock

import pytest
from django.test import Client

from numo9.notifications import mail as outgoing
from numo9.sales.models import Invoice
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import DAY, sales_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    who = people(books["org"])
    owner = Client()
    owner.force_login(who["owner"])
    org = f"/api/v1/o/{books['org'].public_id}"
    return {**books, **who, "client": owner, "org_url": org}


@pytest.fixture
def captured() -> Iterator[list[Any]]:
    sent: list[Any] = []
    with mock.patch.object(
        outgoing.send_email, "apply_async", lambda args=None, **kw: sent.append(args)
    ):
        yield sent


def _post(client: Client, url: str, data: dict[str, Any], **headers: str) -> Any:
    return client.post(url, data, content_type="application/json", headers=headers)


def _resolved_code(ctx: dict[str, Any], province: str = "ON") -> dict[str, Any]:
    answer = _post(
        ctx["client"],
        f"{ctx['org_url']}/tax/resolve",
        {
            "side": "sales",
            "date": DAY.isoformat(),
            "contact": str(ctx["customers"][province].public_id),
            "lines": [{"account": str(ctx["revenue"].public_id), "item": None}],
        },
    )
    assert answer.status_code == 200, answer.content
    (line,) = answer.json()["lines"]
    return dict(line)


def _body(ctx: dict[str, Any], code: str, quantity: str = "10") -> dict[str, Any]:
    return {
        "customer": str(ctx["customers"]["ON"].public_id),
        "date": DAY.isoformat(),
        "due_date": None,
        "reference": "",
        "lines": [
            {
                "item": None,
                "description": "Brake service",
                "quantity": quantity,
                "unit_price": "100.00",
                "discount_type": "none",
                "discount_value": "0",
                "account": str(ctx["revenue"].public_id),
                "tax_code": code,
            }
        ],
    }


def test_ontario_customer_previews_hst_13(ctx: dict[str, Any]) -> None:
    line = _resolved_code(ctx)
    assert line["province"] == "ON" and line["tax_code"] is not None
    calculated = _post(
        ctx["client"],
        f"{ctx['org_url']}/documents/sales/calculate",
        {
            "kind": "invoice",
            "date": DAY.isoformat(),
            "contact": str(ctx["customers"]["ON"].public_id),
            "lines": [
                {
                    "account": str(ctx["revenue"].public_id),
                    "quantity": "10",
                    "unit_price": "100.00",
                    "tax_code": line["tax_code"]["id"],
                }
            ],
        },
    )
    assert calculated.status_code == 200, calculated.content
    totals = calculated.json()
    assert (totals["subtotal"], totals["tax_total"], totals["total"]) == (
        "1000.00",
        "130.00",
        "1130.00",
    )
    (component,) = totals["tax_by_component"]
    assert component["amount"] == "130.00" and component["name"].startswith("HST")
    (line_tax,) = totals["lines"][0]["taxes"]
    assert line_tax["rate"] in ("13", "0.13") and line_tax["amount"] == "130.00"


def test_create_with_one_idempotency_key_makes_one_draft(ctx: dict[str, Any]) -> None:
    client, url = ctx["client"], f"{ctx['org_url']}/invoices"
    code = _resolved_code(ctx)["tax_code"]["id"]
    body = _body(ctx, code)

    first = _post(client, url, body, **{"Idempotency-Key": "mob-inv-1"})
    again = _post(client, url, body, **{"Idempotency-Key": "mob-inv-1"})
    assert (first.status_code, again.status_code) == (201, 201), first.content
    assert again.json()["id"] == first.json()["id"]
    assert again["Idempotent-Replayed"] == "true"
    assert first.json()["total"] == "1130.00" and first.json()["status"] == "draft"
    with org_context(ctx["org"]):
        assert Invoice.objects.filter(deleted_at__isnull=True).count() == 1

    # The same key for another body → 422; a new key → a new draft.
    other = _post(client, url, _body(ctx, code, "9"), **{"Idempotency-Key": "mob-inv-1"})
    assert (other.status_code, other.json()["code"]) == (422, "public_api.idempotency_key_reused")
    assert (
        _post(client, url, _body(ctx, code, "9"), **{"Idempotency-Key": "mob-inv-2"}).status_code
        == 201
    )

    # A body the serializer refuses leaves the key free for the corrected one.
    bad = _post(client, url, {**body, "date": "not a date"}, **{"Idempotency-Key": "mob-inv-3"})
    assert bad.status_code == 400
    assert _post(client, url, body, **{"Idempotency-Key": "mob-inv-3"}).status_code == 201

    # Without the header (the web editor): unchanged, every POST creates.
    assert _post(client, url, body).status_code == 201
    assert _post(client, url, body).status_code == 201
    with org_context(ctx["org"]):
        assert Invoice.objects.filter(deleted_at__isnull=True).count() == 5


def test_approve_posts_a_balanced_journal_then_send(
    ctx: dict[str, Any], s3: str, captured: list[Any]
) -> None:
    client, base = ctx["client"], f"{ctx['org_url']}/invoices"
    code = _resolved_code(ctx)["tax_code"]["id"]
    made = _post(client, base, _body(ctx, code), **{"Idempotency-Key": "mob-inv-9"}).json()
    url = f"{base}/{made['id']}"

    approved = _post(client, f"{url}/approve", {})
    assert approved.status_code == 200, approved.content
    detail = approved.json()
    assert detail["status"] == "approved" and detail["number"]
    journal = client.get(f"{url}/preview").json()["journal"]
    assert journal["posted"] is True
    debit = sum(Decimal(row["debit"]) for row in journal["lines"])
    credit = sum(Decimal(row["credit"]) for row in journal["lines"])
    assert debit == credit == Decimal("1130.00")
    awaiting = client.get(base, {"tab": "awaiting_payment"}).json()
    assert [row["id"] for row in awaiting["results"]] == [made["id"]]

    defaults = client.get(f"{url}/email").json()
    assert defaults["sendable"] is True and defaults["language"]
    sent = _post(
        client,
        f"{url}/email",
        {
            "to": ["ap@oncustomer.example"],
            "subject": defaults["subject"],
            "message": defaults["message"],
            "language": defaults["language"],
        },
    )
    assert sent.status_code == 201, sent.content
    after = client.get(url).json()
    assert after["status"] == "sent" and after["sent_at"]
    awaiting = client.get(base, {"tab": "awaiting_payment"}).json()
    assert [row["id"] for row in awaiting["results"]] == [made["id"]]
