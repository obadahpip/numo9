"""P-02-T14 — receipt screen + "Download receipt": the download equals the stored PDF.

After a payment succeeds (the receipt task run inline), the public status says the receipt is
available with its number, and GET /api/v1/public/pay/<token>/receipt?payment=<id> answers the
exact bytes of the Document stored in the organisation's files (the same file attached to the
invoice), as an attachment, never cached; another link's token can't fetch it. The screen side
(receipt view, the download link and its bytes) is the Playwright spec e2e/pay-page.spec.ts.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import Client, override_settings

from numo9.files.storage import open_object
from numo9.payments import tasks
from numo9.payments.intents import prepare_intent
from numo9.payments.paylinks import issue_link
from numo9.payments.resolver import resolve
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.paylink_helpers import intent_event, invoice_books
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    cache.clear()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def test_the_download_equals_the_stored_pdf(
    s3: str, django_capture_on_commit_callbacks: Any
) -> None:
    books = invoice_books()
    _link, token = issue_link(books["invoice"])
    payment, _s = prepare_intent(resolve(token))
    run = tasks.issue_receipt_task.run
    with (
        mock.patch.object(tasks.issue_receipt_task, "delay", side_effect=run),
        django_capture_on_commit_callbacks(execute=True),
    ):
        intent_event(books, payment, "succeeded")
    client = Client()
    base = f"/api/v1/public/pay/{token}"
    status = client.get(f"{base}/status", {"payment": str(payment.public_id)}).json()
    assert status["status"] == "succeeded" and status["receipt_available"] is True
    assert status["receipt_number"].startswith("R-") and status["balance"] == "0.00"
    response = client.get(f"{base}/receipt", {"payment": str(payment.public_id)})
    assert response.status_code == 200 and response["Content-Type"] == "application/pdf"
    assert response["Content-Disposition"].startswith('attachment; filename="receipt-R-')
    assert response["Cache-Control"] == "private, no-store"
    with org_context(books["org"]):
        payment.refresh_from_db()
        handle = open_object(payment.receipt_document.file_key)  # type: ignore[union-attr]
        stored = handle.read()
        handle.close()
    assert response.content == stored and stored.startswith(b"%PDF")
    other = approve(draft(books, [("1", "50.00", "sales.ON.standard")]), books["owner"])
    _l, other_token = issue_link(other)
    stranger = client.get(
        f"/api/v1/public/pay/{other_token}/receipt", {"payment": str(payment.public_id)}
    )
    assert stranger.status_code == 404
