"""D-03b-T18/T20 — what the revision screens read from the invoices API: every invoice row (the
list and the detail) carries its current ``revision`` (``None`` before approval, 0 as first
approved) and the ``number_display`` it is shown with ("101-1"), so the editor names the next
revision and lists show the "Revised" badge — without a query per row."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from numo9.sales.posting import approve
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = sales_books()
    who = people(books["org"])
    client = Client()
    client.force_login(who["owner"])
    invoice = approve(draft(books, [("10", "100.00", "sales.ON.standard")]), who["owner"])
    base = f"/api/v1/o/{books['org'].public_id}/invoices"
    return {**books, **who, "client": client, "invoice": invoice, "base": base}


def revise_once(ctx: dict[str, Any], quantity: str = "9") -> None:
    url = f"{ctx['base']}/{ctx['invoice'].public_id}"
    detail = ctx["client"].get(url)
    lines = [
        {
            "description": line["description"],
            "quantity": quantity,
            "unit_price": line["unit_price"],
            "account": line["account"]["id"],
            "tax_code": line["tax_code"]["id"],
        }
        for line in detail.json()["lines"]
    ]
    saved = ctx["client"].post(
        f"{url}/revisions",
        {"reason": "Price correction", "lines": lines},
        content_type="application/json",
        headers={"If-Match": detail["ETag"]},
    )
    assert saved.status_code == 201, saved.content


def test_rows_carry_the_current_revision(ctx: dict[str, Any]) -> None:
    client, invoice = ctx["client"], ctx["invoice"]
    url = f"{ctx['base']}/{invoice.public_id}"
    first = client.get(url).json()
    assert (first["revision"], first["number_display"]) == (0, invoice.number)

    revise_once(ctx)
    detail = client.get(url).json()
    assert (detail["revision"], detail["number_display"]) == (1, f"{invoice.number}-1")
    assert detail["number"] == invoice.number  # the invoice keeps its number

    draft(ctx, [("1", "5.00", "sales.ON.standard")])
    with CaptureQueriesContext(connection) as queries:
        listed = client.get(ctx["base"]).json()["results"]
    rows = {row["number"]: row for row in listed}
    assert (rows[invoice.number]["revision"], rows[invoice.number]["number_display"]) == (
        1,
        f"{invoice.number}-1",
    )
    (unposted,) = [row for row in listed if not row["number"]]
    assert (unposted["revision"], unposted["number_display"]) == (None, "")
    revisions = [q["sql"] for q in queries.captured_queries if "sales_invoicerevision" in q["sql"]]
    assert len(revisions) <= 1  # joined, never one query per row


def test_pdf_of_one_revision(ctx: dict[str, Any]) -> None:
    """The selector's "PDF" of a superseded revision: that revision as issued, watermarked."""
    import io

    import pypdf

    def text(response: Any) -> str:
        assert response.status_code == 200, response.content
        assert response["Content-Type"] == "application/pdf"
        pages = pypdf.PdfReader(io.BytesIO(response.content)).pages
        return " ".join(page.extract_text() for page in pages)

    client, invoice = ctx["client"], ctx["invoice"]
    revise_once(ctx)
    pdf = f"{ctx['base']}/{invoice.public_id}/pdf"
    old = client.get(pdf, {"revision": "0"})
    assert "Superseded" in text(old)
    assert old["Content-Disposition"] == f'inline; filename="invoice-{invoice.number}.pdf"'
    new = client.get(pdf, {"revision": "1"})
    assert "Superseded" not in text(new)
    assert new["Content-Disposition"] == f'inline; filename="invoice-{invoice.number}-1.pdf"'
    assert client.get(pdf, {"revision": "7"}).status_code == 404
    assert client.get(pdf, {"revision": "x"}).status_code == 404


def test_diff_names_each_tax_component(ctx: dict[str, Any]) -> None:
    """The diff view (D-03b-T21) labels a tax change with the component's printed name."""
    revise_once(ctx)
    diff = ctx["client"].get(f"{ctx['base']}/{ctx['invoice'].public_id}/revisions/1/diff").json()
    assert diff["taxes"]
    for row in diff["taxes"].values():
        assert row["name"] == "HST (ON)"
        assert (row["before"], row["after"]) == ("130.00", "117.00")
    (line,) = diff["lines"]
    assert line["change"] == "changed"
    assert (line["before"]["amount"], line["after"]["amount"]) == ("1000.00", "900.00")
