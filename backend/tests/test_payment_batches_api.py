"""E-06-T11 — batch payments and cheques API: the builder's candidates (EFT exclusions), create and
rebuild a draft, EFT generate → download (checksum header) → mark sent → confirm, cheque batches
issue cheques; the register lists, voids (reason required), reprints, prints, marks cleared in
bulk and exports positive pay; EFT settings and supplier bank details come back masked;
cancelling a batch reverses it; permissions, the OpenAPI schema, the tenant sweep and the
permission check."""

from __future__ import annotations

import datetime as dt
import hashlib
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.purchases import cheques
from numo9.purchases.models import ChequeSequence
from numo9.tenancy.context import org_context
from tests.bill_helpers import member
from tests.payment_helpers import DAY, fund, payment_books, posted_bill

pytestmark = pytest.mark.django_db
PAY_DAY = "2026-06-25"
EFT = {
    "originator_id": "AB12345678",
    "data_centre": "00310",
    "short_name": "REFINED INT",
    "long_name": "Refined Interiors Inc.",
    "return_institution": "003",
    "return_transit": "12345",
    "return_account": "1234567",
}


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    client = Client()
    client.force_login(books["owner"])
    org = books["org"].public_id
    return {**books, "client": client, "base": f"/api/v1/o/{org}"}


def post(client: Client, url: str, data: dict[str, Any] | None = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def put(client: Client, url: str, data: dict[str, Any]) -> Any:
    return client.put(url, data, content_type="application/json")


def payload(books: dict[str, Any], method: str, *bills: Any, amount: str = "") -> dict[str, Any]:
    return {
        "bank_account": str(books["bank"].public_id),
        "method": method,
        "payment_date": PAY_DAY,
        "reference": "June run",
        "payments": [
            {"bill": str(b.public_id), "amount": amount or f"{b.amount_due:.2f}"} for b in bills
        ],
    }


def test_eft_flow(books: dict[str, Any]) -> None:
    client, base = books["client"], books["base"]
    one = posted_bill(books, "300.00", "E-1")
    candidates = client.get(
        f"{base}/payment-batches/candidates",
        {"bank_account": str(books["bank"].public_id), "method": "eft"},
    ).json()
    assert candidates["results"][0]["excluded"] == "No bank details for EFT on the supplier."
    refused = post(client, f"{base}/payment-batches", payload(books, "eft", one))
    assert refused.status_code == 400 and refused.json()["code"] == "purchases.eft.no_bank_details"
    bank_details = put(
        client,
        f"{base}/suppliers/{books['supplier'].public_id}/bank-details",
        {"institution": "004", "transit": "54321", "account_number": "000123456789"},
    )
    assert bank_details.json()["account_number"] == "••••6789"
    settings = put(client, f"{base}/eft-settings/{books['bank'].public_id}", EFT).json()
    assert settings["originator_id"] == "••••5678" and settings["missing"] == []
    made = post(client, f"{base}/payment-batches", payload(books, "eft", one))
    assert made.status_code == 201, made.content
    batch = made.json()
    assert (batch["status"], batch["total"], len(batch["payments"])) == ("draft", "300.00", 1)
    url = f"{base}/payment-batches/{batch['id']}"
    assert client.get(f"{url}/file").status_code == 404
    generated = post(client, f"{url}/generate").json()
    assert generated["status"] == "generated" and generated["file_creation_number"] == 1
    download = client.get(f"{url}/file")
    assert download["X-Checksum-SHA256"] == hashlib.sha256(download.content).hexdigest()
    assert download["Content-Disposition"].startswith('attachment; filename="CPA005-')
    assert post(client, f"{url}/mark-sent").json()["status"] == "sent"
    assert post(client, f"{url}/confirm").json()["status"] == "confirmed"
    listed = client.get(f"{base}/payment-batches", {"status": "confirmed"}).json()
    assert listed["count"] == 1 and listed["counts"]["confirmed"] == 1


def test_cheque_flow_register_and_cancel(books: dict[str, Any]) -> None:
    client, base = books["client"], books["base"]
    with org_context(books["org"]):
        bank = books["bank"]
        bank.transit_number, bank.institution_number = "12345", "003"
        bank.save()
        cheques.set_next_number(bank, 500)
        row = ChequeSequence.objects.get(bank_account=bank)
        row.account_number = "1234567"
        row.save()
    one, two = posted_bill(books, "100.00", "C-1"), posted_bill(books, "50.00", "C-2")
    batch = post(client, f"{base}/payment-batches", payload(books, "cheque", one)).json()
    url = f"{base}/payment-batches/{batch['id']}"
    rebuilt = client.patch(
        url, payload(books, "cheque", one, two), content_type="application/json"
    ).json()
    assert rebuilt["total"] == "150.00"
    issued = post(client, f"{url}/issue-cheques").json()
    assert issued["status"] == "generated"
    assert [c["number"] for c in issued["cheques"]] == ["000500"]  # one per supplier
    cheque = issued["cheques"][0]
    register = client.get(f"{base}/cheques", {"status": "issued"}).json()
    assert register["results"][0]["id"] == cheque["id"] and register["presets"]
    pdf = client.get(f"{base}/cheques/{cheque['id']}/pdf")
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    printed = post(client, f"{base}/cheques/print", {"cheques": [cheque["id"]]})
    assert printed.status_code == 200
    assert client.get(f"{base}/cheques/{cheque['id']}").json()["status"] == "printed"
    reprinted = post(client, f"{base}/cheques/{cheque['id']}/reprint", {"reason": "Jam"}).json()
    assert reprinted["number"] == "000501" and reprinted["reissue_of"] == "000500"
    no_reason = post(client, f"{base}/cheques/{reprinted['id']}/void", {"reason": " "})
    assert no_reason.status_code == 400
    voided = post(client, f"{base}/cheques/{reprinted['id']}/void", {"reason": "Lost"}).json()
    assert voided["status"] == "void"
    detail = client.get(url).json()
    assert {p["status"] for p in detail["payments"]} == {"void"} and detail["total"] == "0.00"
    csv = client.get(
        f"{base}/cheques/positive-pay",
        {
            "bank_account": str(books["bank"].public_id),
            "preset": "generic",
            "date_from": "2026-06-01",
            "date_to": "2026-06-30",
        },
    )
    assert csv.status_code == 200 and b"000500" not in csv.content and b"500," in csv.content
    cancelled = post(client, f"{url}/cancel", {"reason": "Wrong run"}).json()
    assert cancelled["status"] == "cancelled"


def test_mark_cleared_in_bulk(books: dict[str, Any]) -> None:
    client, base = books["client"], books["base"]
    made = [cheques.issue(books["bank"], books["supplier"], Decimal(a), DAY) for a in ("10", "20")]
    ids = [str(c.public_id) for c in made]
    refused = post(client, f"{base}/cheques/mark-cleared", {"cheques": ids})
    assert refused.json()["code"] == "purchases.cheque.bad_move"  # not printed yet
    for cheque in made:
        cheques.change_status(cheque, "printed")
    done = post(client, f"{base}/cheques/mark-cleared", {"cheques": ids, "cleared_on": PAY_DAY})
    assert [r["status"] for r in done.json()["results"]] == ["cleared", "cleared"]
    assert post(client, f"{base}/cheques/{ids[0]}/stale").status_code == 400


def test_permissions_schema_and_sweep(books: dict[str, Any]) -> None:
    client, base = books["client"], books["base"]
    batch = post(
        client, f"{base}/payment-batches", payload(books, "bank", posted_bill(books, "9", "P-1"))
    ).json()
    posted = post(client, f"{base}/payment-batches/{batch['id']}/post").json()
    assert posted["status"] == "confirmed"
    employee = member(books["org"], "emp@refined.ca", "employee")
    other = Client()
    other.force_login(employee)
    assert post(
        other, f"{base}/payment-batches/{batch['id']}/cancel", {"reason": "x"}
    ).status_code in (
        403,
        404,
    )
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for path in (
        "payment-batches",
        "payment-batches/candidates",
        "payment-batches/{public_id}/generate",
        "payment-batches/{public_id}/file",
        "payment-batches/{public_id}/mark-sent",
        "payment-batches/{public_id}/issue-cheques",
        "payment-batches/{public_id}/cancel",
        "cheques",
        "cheques/{public_id}/void",
        "cheques/{public_id}/reprint",
        "cheques/mark-cleared",
        "cheques/positive-pay",
        "eft-settings/{public_id}",
    ):
        assert f"/api/v1/o/{{org}}/{path}" in schema.getvalue(), path
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())


def test_candidates_show_the_open_discount(books: dict[str, Any]) -> None:
    from django.utils import timezone

    from numo9.contacts.models import PaymentTerm

    today = timezone.localdate()
    with org_context(books["org"]):
        term = PaymentTerm.objects.get(code="2_10_net_30")
    posted_bill(books, "500.00", "T-1", date=today, terms=term)
    rows = (
        books["client"]
        .get(
            f"{books['base']}/payment-batches/candidates",
            {"bank_account": str(books["bank"].public_id), "method": "cheque"},
        )
        .json()["results"]
    )
    offer = next(r for r in rows if r["supplier_invoice_no"] == "T-1")["discount"]
    assert offer == {
        "amount": "10.00",
        "pct": "2.00",
        "until": (today + dt.timedelta(days=10)).isoformat(),
        "days_left": 10,
    }
