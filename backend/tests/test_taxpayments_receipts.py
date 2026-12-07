"""G-09-T24 — receipt PDF (Letter / inch, EN / FR keys: obligation, period, program account,
amount, route, confirmation number, JE ref) stored in Documents tagged with the tax period.
Acceptance: the receipt is stored once."""

from __future__ import annotations

from typing import Any

import pytest
from freezegun import freeze_time
from pypdf import PdfReader

from numo9.files import storage
from numo9.files.models import Document
from numo9.jobs.models import JobRun
from numo9.taxpayments.assisted import record_payment
from numo9.taxpayments.models import TaxPaymentError
from numo9.taxpayments.payments import start_payment
from numo9.taxpayments.receipts import JOB, issue_receipt, receipt_context, receipt_pdf
from numo9.taxpayments.tasks import receipt_job
from numo9.tenancy.context import org_context
from tests.taxpayment_flow_helpers import ready
from tests.taxpayment_helpers import D

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def frozen() -> Any:
    with freeze_time("2026-10-25 15:00:00", tick=True):
        yield


def recorded(ctx: dict[str, Any]) -> Any:
    return record_payment(
        ctx["obl"],
        ctx["owner"],
        paid_on=D(2026, 10, 24),
        confirmation_no="CRA-998877",
        source_account=ctx["bank"],
    )


def pdf_text(data: bytes) -> tuple[str, Any]:
    import io

    reader = PdfReader(io.BytesIO(data))
    return "\n".join(page.extract_text() for page in reader.pages), reader.pages[0].mediabox


def test_receipt_stored_once_tagged_with_the_tax_period(s3: str, sent: list[Any]) -> None:
    ctx = ready()
    org = ctx["org"]
    payment = recorded(ctx)
    # the confirmation queued the receipt job once (keyed by the payment)
    [message] = [m for m in sent if m["task"] == JOB]
    assert message["kwargs"]["payment"] == str(payment.public_id)
    receipt_job.apply(kwargs=message["kwargs"], task_id=message["task_id"]).get()
    with org_context(org):
        payment.refresh_from_db()
        document = Document.objects.get(pk=payment.receipt_id)
    assert document.name.startswith("tax-payment-gst-hst-2026-09-30-") and document.name.endswith(
        ".pdf"
    )
    assert document.tags == ["tax-payment-receipt", "gst_hst", "2026-07-01/2026-09-30"]
    assert (document.period, document.tax_year) == ("2026-09", 2026)
    with storage.open_object(document.file_key) as stored:
        data = stored.read()
    text, box = pdf_text(data)
    assert (float(box.width), float(box.height)) == (612.0, 792.0)  # Letter
    for expected in (
        "Tax payment receipt",
        "Maple & Pine Supply Co.",
        "123456782RT0001",
        "$1,234.56",
        "CRA-998877",
        "Paid on the CRA or Revenu Québec site",
        f"Journal entry {payment.journal.number}",
        "Chequing",
    ):
        assert expected in text, expected

    # stored once: a second issue and a re-queued confirmation change nothing
    again = issue_receipt(payment)
    assert again.receipt_id == document.pk
    with org_context(org):
        assert Document.objects.filter(tags__contains=["tax-payment-receipt"]).count() == 1
        assert JobRun.platform_runs.filter(task_name=JOB).count() == 1


def test_french_receipt_and_refusal_before_confirmation(s3: str) -> None:
    ctx = ready("Érablière Tremblay inc.")
    org = ctx["org"]
    org.locale = "fr-ca"
    org.save(update_fields=["locale"])
    pending = start_payment(ctx["obl"]).payment
    with pytest.raises(TaxPaymentError) as refused:
        issue_receipt(pending)
    assert refused.value.error_dict["status"][0].code == "taxpayments.receipt.not_confirmed"
    with org_context(org):
        from numo9.taxpayments.cancel import cancel

        cancel(pending, ctx["owner"])
    payment = recorded(ctx)
    labels = [label for label, _ in receipt_context(payment, "fr-ca")["rows"]]
    assert "Numéro de confirmation" in labels and "Compte de programme" in labels
    text, _ = pdf_text(receipt_pdf(payment))
    assert "Reçu de paiement fiscal" in text
    assert "1 234,56 $" in text.replace(" ", " ").replace("\xa0", " ")
