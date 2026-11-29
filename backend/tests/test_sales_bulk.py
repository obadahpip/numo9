"""D-09-T04 — bulk actions of the invoices list, as a background job with a result per row.

Acceptance: 200 invoices bulk-sent with a status per row — each sent once (a redelivered job
sends nothing twice), a draft and an invoice whose customer has nobody to email are skipped with
their reason, never silently. Also: approve (drafts approved, posted ones skipped), statements
(one row per customer), export (current revision figures), print (one PDF), permissions.
"""

from __future__ import annotations

from typing import Any
from unittest import mock

import pypdfium2 as pdfium
import pytest

from numo9.accounts.models import User
from numo9.bulk.models import RowOutcome
from numo9.contacts.models import ContactPerson
from numo9.sales.bulk import (
    JOB,
    BulkRefused,
    create_job,
    execute,
    export_csv,
    print_pdf,
    results_csv,
    run_sales_bulk_job,
)
from numo9.sales.models import (
    Invoice,
    InvoiceEmail,
    InvoiceStatus,
    SalesBulkJob,
    SalesBulkStatus,
)
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.job_helpers import deliver
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db
HST = "sales.ON.standard"


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books("Maple Leaf Supply Ltd.")
    books.update(people(books["org"]))
    org = books["org"]
    with org_context(org):
        ContactPerson.objects.create(
            organisation=org,
            contact=books["customers"]["ON"],
            first_name="Ana",
            email="ap@oncustomer.ca",
            include_in_emails=True,
            is_primary=True,
        )
    return books


def posted(books: dict[str, Any], quantity: str = "1", province: str = "ON") -> Invoice:
    return approve(draft(books, [(quantity, "100.00", HST)], province=province), books["owner"])


def run(job: SalesBulkJob, sent: list[dict[str, Any]]) -> dict[str, int]:
    messages = [
        m for m in sent if m["task"] == JOB and m["kwargs"]["bulk_job"] == str(job.public_id)
    ]
    assert len(messages) == 1  # started once
    result: dict[str, int] = deliver(run_sales_bulk_job, messages[0])
    return result


def outcomes(job: SalesBulkJob) -> dict[str, tuple[str, str]]:
    with org_context(job.organisation):
        return {row.label: (row.outcome, row.reason) for row in job.rows.all()}


def test_200_invoices_bulk_sent_with_a_status_per_row(
    books: dict[str, Any], s3: str, sent: list[dict[str, Any]]
) -> None:
    invoices = [posted(books) for _ in range(200)]
    no_one = posted(books, province="BC")  # nobody at the BC customer receives emails
    still_draft = draft(books, [("1", "100.00", HST)])
    chosen = [*invoices, no_one, still_draft]
    with mock.patch("numo9.sales.pdf.render_invoice_pdf", return_value=b"%PDF-1.4 stub"):
        job = create_job(books["org"], books["owner"], "send", [i.public_id for i in chosen])
        assert (job.total, job.status) == (202, SalesBulkStatus.QUEUED)
        counts = run(job, sent)
    assert counts == {
        "pending": 0,
        "succeeded": 200,
        "skipped": 2,
        "failed": 0,
        "cancelled": 0,
    }
    found = outcomes(job)
    assert found[no_one.number] == (RowOutcome.SKIPPED, "no_recipient")
    assert found["Draft invoice"] == (RowOutcome.SKIPPED, "not_sendable")
    org = books["org"]
    with org_context(org):
        job.refresh_from_db()
        assert job.status == SalesBulkStatus.COMPLETED and job.finished_at is not None
        assert [r.position for r in job.rows.all()] == list(range(202))  # in the order selected
        assert all(r.processed_at for r in job.rows.all())
        assert Invoice.objects.filter(status=InvoiceStatus.SENT).count() == 200
        assert InvoiceEmail.objects.count() == 200
        # a rerun (redelivery, retry) takes only pending rows: nothing is sent twice
        execute(job)
        assert InvoiceEmail.objects.count() == 200
        lines = results_csv(job).decode("utf-8-sig").splitlines()
    assert len(lines) == 1 + 202
    assert "Nobody at this customer receives emails" in lines[201]


def test_bulk_approve(books: dict[str, Any], sent: list[dict[str, Any]]) -> None:
    drafts = [draft(books, [("1", "100.00", HST)]) for _ in range(3)]
    done = posted(books)
    job = create_job(
        books["org"], books["owner"], "approve", [i.public_id for i in [*drafts, done]]
    )
    assert run(job, sent)["succeeded"] == 3
    with org_context(books["org"]):
        statuses = {i.status for i in Invoice.objects.filter(pk__in=[d.pk for d in drafts])}
        assert statuses == {InvoiceStatus.APPROVED}
        row = job.rows.get(invoice=done)
        assert (row.outcome, row.reason) == (RowOutcome.SKIPPED, "not_draft")
        assert row.message.startswith("Not a draft")


def test_statements_one_row_per_customer(
    books: dict[str, Any], s3: str, sent: list[dict[str, Any]]
) -> None:
    on = [posted(books), posted(books, "2")]
    bc = posted(books, province="BC")
    job = create_job(books["org"], books["owner"], "statements", [i.public_id for i in [*on, bc]])
    assert job.total == 2
    run(job, sent)
    found = outcomes(job)
    assert found["ON Customer Ltd"] == (RowOutcome.SUCCEEDED, "")
    assert found["BC Customer Ltd"] == (RowOutcome.SKIPPED, "no_recipient")


def test_export_and_print(books: dict[str, Any], s3: str, sent: list[dict[str, Any]]) -> None:
    first, second = posted(books), posted(books, "3")
    job = create_job(books["org"], books["owner"], "export", [first.public_id, second.public_id])
    run(job, sent)
    with org_context(books["org"]):
        content, name = export_csv(job)
    lines = content.decode("utf-8-sig").splitlines()
    assert name.startswith("invoices-") and name.endswith(".csv")
    assert lines[0].startswith("Number,Customer")
    assert lines[1].startswith(f"{first.number},ON Customer Ltd")
    assert lines[2].endswith(",339.00,339.00")  # total and amount due
    job = create_job(books["org"], books["owner"], "print", [first.public_id, second.public_id])
    run(job, sent)
    with org_context(books["org"]):
        pdf, pdf_name = print_pdf(job)
    assert pdf_name.endswith(".pdf")
    assert len(pdfium.PdfDocument(pdf)) >= 2


def test_refusals(books: dict[str, Any], sent: list[dict[str, Any]]) -> None:
    invoice = posted(books)
    stranger = User.objects.create_user("nobody@else.ca", name="No Body")
    with pytest.raises(BulkRefused) as denied:
        create_job(books["org"], stranger, "approve", [invoice.public_id])
    assert denied.value.code == "permission_denied"
    with pytest.raises(BulkRefused) as unknown:
        create_job(books["org"], books["owner"], "send", ["5d1b7c8e-0000-4000-8000-000000000000"])
    assert unknown.value.code == "sales.bulk.invoices"
    with pytest.raises(BulkRefused) as bad:
        create_job(books["org"], books["owner"], "archive", [invoice.public_id])
    assert bad.value.code == "sales.bulk.action"
    with pytest.raises(BulkRefused) as empty:
        create_job(books["org"], books["owner"], "send", [])
    assert empty.value.code == "sales.bulk.empty"
