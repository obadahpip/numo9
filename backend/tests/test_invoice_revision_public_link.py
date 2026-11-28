"""D-03b-T23 — the invoice email's "View invoice" link always resolves to the current revision:
before any revision it shows the PDF that was sent; once the invoice is revised the old link
redirects to the public invoice page, whose data says "revised" (the link was for 101, the
invoice is now 101-1) and whose PDF is the current revision's. A void invoice's link and a bad
token answer 404; the routes are public and in the OpenAPI schema."""

from __future__ import annotations

import io
from io import StringIO
from typing import Any

import pypdf
import pytest
from django.conf import settings
from django.core.management import call_command
from django.test import Client

from numo9.contacts.models import ContactPerson
from numo9.sales.email import send_invoice, view_token
from numo9.sales.posting import approve, void
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx(s3: str) -> dict[str, Any]:
    books = sales_books("Maple Leaf Supply Ltd.")
    owner = people(books["org"])["owner"]
    with org_context(books["org"]):
        ContactPerson.objects.create(
            organisation=books["org"],
            contact=books["customers"]["ON"],
            first_name="Ana",
            email="ap@oncustomer.ca",
            include_in_emails=True,
            is_primary=True,
        )
    invoice = approve(draft(books, [("10", "100.00", "sales.ON.standard")]), owner)
    with org_context(books["org"]):
        row = send_invoice(invoice, owner)
    staff = Client()
    staff.force_login(owner)
    return {**books, "owner": owner, "invoice": invoice, "token": view_token(row), "staff": staff}


def revise(ctx: dict[str, Any]) -> None:
    url = f"/api/v1/o/{ctx['org'].public_id}/invoices/{ctx['invoice'].public_id}"
    detail = ctx["staff"].get(url)
    lines = [
        {
            "description": line["description"],
            "quantity": "9",
            "unit_price": line["unit_price"],
            "account": line["account"]["id"],
            "tax_code": line["tax_code"]["id"],
        }
        for line in detail.json()["lines"]
    ]
    saved = ctx["staff"].post(
        f"{url}/revisions",
        {"reason": "Nine hours", "lines": lines},
        content_type="application/json",
        headers={"If-Match": detail["ETag"]},
    )
    assert saved.status_code == 201, saved.content


def text(pdf: bytes) -> str:
    return " ".join(p.extract_text() for p in pypdf.PdfReader(io.BytesIO(pdf)).pages)


def test_link_follows_the_current_revision(ctx: dict[str, Any]) -> None:
    public, token, number = Client(), ctx["token"], ctx["invoice"].number
    before = public.get(f"/api/v1/invoice-view/{token}")
    assert before.status_code == 200 and before["Content-Type"] == "application/pdf"
    shown = public.get(f"/api/v1/invoice-view/{token}/current").json()
    assert (shown["revised"], shown["number"], shown["sent_number"]) == (False, number, number)

    revise(ctx)
    old = public.get(f"/api/v1/invoice-view/{token}")
    assert old.status_code == 302
    assert old["Location"] == f"{settings.FRONTEND_URL}/i/{token}"
    page = public.get(f"/api/v1/invoice-view/{token}/current")
    assert page.status_code == 200
    body = page.json()
    assert (body["revised"], body["sent_number"], body["number"]) == (True, number, f"{number}-1")
    assert (body["total"], body["revision"], body["currency"]) == ("1017.00", 1, "CAD")
    assert body["revised_on"] and body["organisation"] and body["customer"]
    assert body["pdf"] == f"/api/v1/invoice-view/{token}/pdf"
    pdf = public.get(body["pdf"])
    assert pdf.status_code == 200 and pdf["Content-Type"] == "application/pdf"
    assert pdf["Content-Disposition"] == f'inline; filename="invoice-{number}-1.pdf"'
    printed = text(pdf.content)
    assert "1,017.00" in printed and "Superseded" not in printed


def test_bad_or_void_links(ctx: dict[str, Any]) -> None:
    public = Client()
    for path in ("", "/current", "/pdf"):
        assert public.get(f"/api/v1/invoice-view/not-a-token{path}").status_code == 404
    void(ctx["invoice"], ctx["owner"])
    for path in ("", "/current", "/pdf"):
        assert public.get(f"/api/v1/invoice-view/{ctx['token']}{path}").status_code == 404


def test_schema_sweep_and_permissions(ctx: dict[str, Any]) -> None:
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for path in ("/current", "/pdf"):
        assert f"/api/v1/invoice-view/{{token}}{path}" in schema.getvalue()
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())
