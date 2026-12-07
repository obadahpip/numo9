"""D-08-T04 — the invoice PDF's payment box: pay link URL + QR code, Letter / inch layout.
Acceptance: the QR decodes to the link.

Covers: the payment box of a connected organisation's open invoice carries the chain link; its QR
(SVG drawn inline) decodes — with the test decoder ``tests/qr_decode.py`` — to exactly that URL,
both from the SVG handed to the template and from the vector squares in the rendered PDF itself;
the PDF stays one Letter page (612 × 792 pt) with the box, its URL and the QR inside the 1 in
margins and the pay-advice slip below it; French customer → "Payer en ligne"; no box once paid, or
without active online payments.
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pdfplumber
import pytest
from django.test import override_settings

from numo9.i18n.documents import document_locales
from numo9.payments.chain import chain_link, chain_url
from numo9.payments.disconnect import disconnect
from numo9.sales.pdf import pay_box_context, render_invoice_pdf
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.paylink_helpers import DAY, invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.qr_decode import decode, matrix_from_svg, strip_quiet_zone

pytestmark = pytest.mark.django_db
D = Decimal
LETTER = (612, 792)
MARGIN = 72


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def books() -> dict[str, Any]:
    return invoice_books()


def url_of(books: dict[str, Any]) -> str:
    link = chain_link(books["invoice"])
    assert link is not None
    return chain_url(link)


def qr_from_pdf(page: Any) -> list[list[bool]]:
    """The QR's dark squares as the PDF draws them (vector rectangles) → module matrix."""
    squares = [r for r in page.rects if r["fill"] and abs(r["width"] - r["height"]) < 0.05]
    size = min(r["width"] for r in squares)
    modules = [r for r in squares if abs(r["width"] - size) < 0.05]
    x0 = min(r["x0"] for r in modules)
    top = min(r["top"] for r in modules)
    cells = {(round((r["top"] - top) / size), round((r["x0"] - x0) / size)) for r in modules}
    n = max(max(a, b) for a, b in cells) + 1
    return [[(row, col) in cells for col in range(n)] for row in range(n)]


def test_qr_decodes_to_the_pay_link(books: dict[str, Any]) -> None:
    url = url_of(books)
    with org_context(books["org"]):
        box = pay_box_context(books["invoice"])["pay_box"]
    assert box["url"] == url and box["superseded"] is False
    assert decode(strip_quiet_zone(matrix_from_svg(str(box["qr"])))) == url


def test_pdf_layout_letter_one_page_box_inside_margins(books: dict[str, Any]) -> None:
    url = url_of(books)
    with org_context(books["org"]):
        pdf = render_invoice_pdf(books["invoice"])
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        assert len(document.pages) == 1
        page = document.pages[0]
        assert (round(page.width), round(page.height)) == LETTER
        text = page.extract_text()
        assert "Pay online" in text and "Amount due" in text
        assert url in text.replace("\n", "")
        words = page.extract_words()
        heading = next(w for w in words if w["text"] == "online")
        advice = next(w for w in words if w["text"].startswith("advice"))
        assert heading["top"] < advice["top"]  # the box sits above the pay-advice slip
        url_words = [w for w in words if w["text"] in url and len(w["text"]) > 8]
        assert url_words
        for word in [*url_words, heading]:
            assert word["x0"] >= MARGIN - 1 and word["x1"] <= LETTER[0] - MARGIN + 1
        # the QR as drawn in the PDF decodes to the link, inside the margins too
        assert decode(qr_from_pdf(page)) == url
        squares = [r for r in page.rects if r["fill"]]
        assert min(r["x0"] for r in squares) >= MARGIN - 1
        assert max(r["bottom"] for r in squares) <= LETTER[1] - MARGIN + 1


def test_french_box(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        customer = books["customer"]
        customer.document_language = "fr-ca"  # X-02-T23 (was Contact.language)
        customer.save()
        books["invoice"].refresh_from_db()
        # The invoice was issued (language frozen, X-02-T24) before the customer chose French:
        # render it in the customer's language now, as "Regenerate in other language" does.
        pdf = render_invoice_pdf(books["invoice"], locales=document_locales(customer, books["org"]))
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        assert "Payer en ligne" in document.pages[0].extract_text()


def test_no_box_when_paid_or_gateway_off(books: dict[str, Any]) -> None:
    with org_context(books["org"]):
        receive_payment(
            books["customer"],
            books["bank"],
            DAY,
            D("1130.00"),
            None,
            allocations=[(books["invoice"], D("1130.00"))],
        )
        books["invoice"].refresh_from_db()
        assert pay_box_context(books["invoice"]) == {"pay_box": None}
        pdf = render_invoice_pdf(books["invoice"])
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        assert "Pay online" not in document.pages[0].extract_text()


def test_no_box_without_online_payments(books: dict[str, Any]) -> None:
    disconnect(books["gateway"], books["owner"])
    with org_context(books["org"]):
        assert pay_box_context(books["invoice"]) == {"pay_box": None}
