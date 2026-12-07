"""D-08-T05 — a revision's PDF keeps the invoice's chain link; the superseded banner is P-02's.
Acceptance: the 101 PDF's QR opens the 101-1 page.

Covers: after 101 is revised to 101-1, the PDF of revision 101 (its snapshot, "Superseded"
watermark) still prints the payment box with the SAME chain link and QR (no amount; "This version
was replaced …"); decoding that QR and resolving the token gives the current revision 101-1 at
1,017.00 with superseded_from 101 — the pay page's banner (P-02) — and no new link was made; the
101-1 PDF prints the same URL with its amount; the revision snapshots stored in the database never
contain the URL or token.
"""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from decimal import Decimal

import pdfplumber
import pytest
from django.test import override_settings

from numo9.payments.chain import chain_link, chain_token, chain_url
from numo9.payments.models import InvoicePayLink
from numo9.payments.resolver import resolve
from numo9.sales.models import InvoiceRevision
from numo9.sales.pdf import render_revision_pdf, revision_context
from numo9.tenancy.context import org_context
from tests.paylink_helpers import invoice_books, revise_to
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.qr_decode import decode, matrix_from_svg, strip_quiet_zone

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def test_101_pdf_qr_opens_101_1() -> None:
    books = invoice_books()
    link = chain_link(books["invoice"])
    assert link is not None
    url, token = chain_url(link), chain_token(link)
    assert token is not None
    revise_to(books)
    org = books["org"]
    with org_context(org):
        first, current = InvoiceRevision.objects.filter(invoice=books["invoice"]).order_by(
            "revision"
        )
        old = revision_context(first)
        new = revision_context(current)
    assert old["superseded"] and old["pay_box"]["superseded"] is True
    assert old["pay_box"]["url"] == url == new["pay_box"]["url"]
    assert new["pay_box"]["superseded"] is False
    scanned = decode(strip_quiet_zone(matrix_from_svg(str(old["pay_box"]["qr"]))))
    assert scanned == url and scanned.endswith(f"/pay/{token}")
    state = resolve(scanned.rsplit("/", 1)[1])
    assert state.payable and state.revision.pk == current.pk and state.balance == D("1017.00")
    assert state.superseded_from.pk == first.pk  # P-02's "updated to 101-1" banner
    with org_context(org):
        assert InvoicePayLink.objects.filter(invoice=books["invoice"]).count() == 1
        pdf = render_revision_pdf(first)
        snapshots = json.dumps(
            list(InvoiceRevision.objects.values_list("snapshot", flat=True)), default=str
        )
    assert token not in snapshots and "/pay/" not in snapshots
    with pdfplumber.open(io.BytesIO(pdf)) as document:
        text = document.pages[0].extract_text()
    assert "This version was replaced" in text and url in text.replace("\n", "")
