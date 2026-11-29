"""Bulk actions of the invoices list (D-09-T04): approve, send, send statements, export, print —
as a background job with a result per row (the V-03 bulk-job pattern, ``numo9.bulk.service``,
inside one organisation).

- ``create_job(organisation, user, action, invoices)`` — checks the action's permission (approve:
  ``sales.invoices.approve``; send: ``.send``; statements: ``contacts.contacts.manage``; export
  and print: ``.view``), resolves the selected invoices (public ids of this organisation, not
  deleted — anything else is refused, never skipped silently), stores the job with **one pending
  row per invoice** in the order selected (statements: one per customer of the invoices, by name)
  and starts the job ``numo9.sales.bulk`` (A-08, keyed by the job: started once);
- ``execute(job)`` — the executor. Each row is one transaction: the row is locked, skipped if an
  earlier attempt finished it (a redelivered job never acts twice), the action applied and the
  outcome written **in the same transaction**; an error rolls back that row only (``failed``)
  and the job goes on. When the job ends, every row has an outcome:

  - **approve** — a draft is approved (or sent to Awaiting approval when the organisation's rule
    asks: ``submitted``), an invoice awaiting approval is approved by an approver
    (``approve_waiting``: never by its author); anything else is skipped ``not_draft``; a refusal
    (lock date, filed period, approval limit…) fails the row with its message;
  - **send** — emails the invoice to its customer's people marked "include in emails"
    (``send_invoice``, the default subject and message); a draft or void invoice is skipped
    ``not_sendable``, no address ``no_recipient``;
  - **statements** — emails each customer the outstanding statement as at today (B-02 engine,
    ``send_statement``); skipped ``statements_off`` (preference not email), ``no_balance``,
    ``no_recipient``;
  - **export** — each invoice's figures at its current revision are kept on its row; the CSV is
    built from the rows (``export_csv``);
  - **print** — each invoice's PDF is rendered and stored; ``print_pdf`` joins them into one PDF.

Services write their own audit events (``sales.invoice.approved``, ``.sent`` …), attributed to
the person who started the job with ``sales_bulk_job_id`` in their metadata.
"""

from __future__ import annotations

import csv
import io
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.bulk.models import RowOutcome
from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import current_job, org_job, report_progress, start_job
from numo9.ledger.models import LedgerError
from numo9.tenancy.context import org_context

from .models import (
    Invoice,
    InvoiceStatus,
    SalesBulkAction,
    SalesBulkJob,
    SalesBulkJobRow,
    SalesBulkStatus,
)

JOB = "numo9.sales.bulk"
MAX_ROWS = 1000
ZERO = Decimal("0.00")
#: Action → the organisation permission it needs.
PERMISSIONS: dict[str, str] = {
    SalesBulkAction.APPROVE: "sales.invoices.approve",
    SalesBulkAction.SEND: "sales.invoices.send",
    SalesBulkAction.STATEMENTS: "contacts.contacts.manage",
    SalesBulkAction.EXPORT: "sales.invoices.view",
    SalesBulkAction.PRINT: "sales.invoices.view",
}


class BulkRefused(ValidationError):
    """The job can't be created (``code`` names why; the API answers 400 or 403)."""


class _Skip(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def reason_text(reason: str) -> str:
    texts = {
        "not_draft": _("Not a draft or waiting for approval: nothing to approve."),
        "not_sendable": _("Only an approved invoice can be sent."),
        "no_recipient": _("Nobody at this customer receives emails: add an address."),
        "statements_off": _("This customer doesn't get statements by email."),
        "no_balance": _("Nothing owed: no statement to send."),
        "error": _("Something went wrong with this row; nothing was changed. Try it again."),
    }
    return str(texts.get(reason, reason))


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def create_job(organisation: Any, user: Any, action: str, invoices: list[Any]) -> SalesBulkJob:
    """Store the job and its pending rows and start it (module docstring)."""
    from numo9.rbac.resolver import has_perm

    if action not in SalesBulkAction.values:
        raise BulkRefused(
            _("Choose approve, send, statements, export or print."), "sales.bulk.action"
        )
    if not has_perm(user, organisation, PERMISSIONS[action]):
        raise BulkRefused(_("Your role doesn't allow this action."), "permission_denied")
    wanted: list[str] = []
    for value in invoices:
        try:
            wanted.append(str(uuid.UUID(str(value))))
        except ValueError:
            raise BulkRefused(_("Choose invoices from the list."), "sales.bulk.invoices") from None
    wanted = list(dict.fromkeys(wanted))
    if not wanted:
        raise BulkRefused(_("Select at least one invoice."), "sales.bulk.empty")
    if len(wanted) > MAX_ROWS:
        raise BulkRefused(
            _("Select at most %(max)s invoices at a time.") % {"max": MAX_ROWS},
            "sales.bulk.too_many",
        )
    with org_context(organisation), transaction.atomic():
        found = {
            str(row.public_id): row
            for row in Invoice._base_manager.filter(
                organisation=organisation, public_id__in=wanted, deleted_at__isnull=True
            ).select_related("contact", "current_revision")
        }
        if len(found) != len(wanted):
            raise BulkRefused(_("Choose invoices from the list."), "sales.bulk.invoices")
        chosen = [found[key] for key in wanted]
        job: SalesBulkJob = SalesBulkJob.objects.create(
            organisation=organisation, action=action, created_by=_person(user)
        )
        if action == SalesBulkAction.STATEMENTS:
            customers = {invoice.contact_id: invoice.contact for invoice in chosen}
            ordered = sorted(customers.values(), key=lambda c: (c.display_name.lower(), c.pk))
            rows = [
                SalesBulkJobRow(
                    organisation=organisation,
                    job=job,
                    position=n,
                    contact=customer,
                    label=customer.display_name,
                )
                for n, customer in enumerate(ordered)
            ]
        else:
            rows = [
                SalesBulkJobRow(
                    organisation=organisation,
                    job=job,
                    position=n,
                    invoice=invoice,
                    contact_id=invoice.contact_id,
                    label=_shown(invoice),
                )
                for n, invoice in enumerate(chosen)
            ]
        SalesBulkJobRow.objects.bulk_create(rows)
        job.total = len(rows)
        run = start_job(
            run_sales_bulk_job,
            organisation=organisation,
            key=str(job.public_id),
            created_by=_person(user),
            bulk_job=str(job.public_id),
        )
        job.job_run = run
        job.save(update_fields=["total", "job_run", "updated_at"])
    return job


def _shown(invoice: Invoice) -> str:
    from .current import current_number

    return current_number(invoice) or str(_("Draft invoice"))


# ---- the actions, one row each ------------------------------------------------------------------


def _target(pk: int | None) -> int:
    if pk is None:  # pragma: no cover — the row constraint names a target
        raise LedgerError(_("This row has nothing to act on."), code="sales.bulk.no_target")
    return pk


def _approve(row: SalesBulkJobRow, user: Any) -> dict[str, Any]:
    from .approvals import approve_waiting, submit_or_approve

    invoice = Invoice._base_manager.select_for_update().get(pk=_target(row.invoice_id))
    if invoice.status == InvoiceStatus.AWAITING_APPROVAL:
        done = approve_waiting(invoice, user)
    elif invoice.status == InvoiceStatus.DRAFT:
        done = submit_or_approve(invoice, user)
    else:
        raise _Skip("not_draft")
    return {"status": done.status, "number": done.number}


def _send(row: SalesBulkJobRow, user: Any) -> dict[str, Any]:
    from .email import SENDABLE, invoice_recipients, send_invoice

    invoice = Invoice._base_manager.select_related("contact", "organisation").get(
        pk=_target(row.invoice_id)
    )
    if invoice.status not in SENDABLE:
        raise _Skip("not_sendable")
    if not invoice_recipients(invoice):
        raise _Skip("no_recipient")
    sent = send_invoice(invoice, user)
    return {"recipients": list(sent.recipients), "email": str(sent.public_id)}


def _statement(row: SalesBulkJobRow, user: Any) -> dict[str, Any]:
    from numo9.contacts.models import Contact, StatementPreference, organisation_today
    from numo9.contacts.statement_engine import build_statement
    from numo9.contacts.statements import send_statement, statement_recipients

    contact = Contact._base_manager.get(pk=_target(row.contact_id))
    if contact.statement_pref != StatementPreference.EMAIL:
        raise _Skip("statements_off")
    document = build_statement(
        contact, "outstanding", organisation_today(contact.organisation), side="receivables"
    )
    if document.amount_due <= ZERO:
        raise _Skip("no_balance")
    if not statement_recipients(contact):
        raise _Skip("no_recipient")
    sent = send_statement(contact, document, user=user)
    return {"amount_due": f"{document.amount_due:.2f}", "send": str(sent.public_id)}


def _export(row: SalesBulkJobRow, user: Any) -> dict[str, Any]:
    from .lists import SalesListQuery

    query = SalesListQuery(row.organisation)
    invoice = (
        query.invoices()
        .select_related("contact", "current_revision")
        .get(pk=_target(row.invoice_id))
    )
    return {
        "number": _shown(invoice),
        "customer": invoice.contact.display_name,
        "reference": invoice.reference,
        "date": invoice.date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else "",
        "status": str(InvoiceStatus(invoice.status).label),
        "currency": invoice.currency,
        "total": f"{invoice.current_total:.2f}",  # type: ignore[attr-defined]
        "amount_due": f"{invoice.due:.2f}",  # type: ignore[attr-defined]
    }


def _print(row: SalesBulkJobRow, user: Any) -> dict[str, Any]:
    from numo9.files.storage import new_key, put_bytes

    from .email import pdf_file_name
    from .pdf import render_invoice_pdf

    invoice = Invoice._base_manager.select_related("organisation", "contact").get(
        pk=_target(row.invoice_id)
    )
    key = new_key(invoice.organisation, pdf_file_name(invoice))
    put_bytes(key, render_invoice_pdf(invoice), "application/pdf")
    return {"pdf": key}


ACTIONS = {
    SalesBulkAction.APPROVE: _approve,
    SalesBulkAction.SEND: _send,
    SalesBulkAction.STATEMENTS: _statement,
    SalesBulkAction.EXPORT: _export,
    SalesBulkAction.PRINT: _print,
}


@contextmanager
def _attributed(job: SalesBulkJob) -> Iterator[None]:
    """Every audit event of the job names the person who started it (not "System")."""
    from numo9.audit.context import audit_context, user_label
    from numo9.audit.models import ActorKind

    if job.created_by is None:
        yield
        return
    with audit_context(
        kind=ActorKind.USER,
        user=job.created_by,
        label=user_label(job.created_by),
        meta={"sales_bulk_job_id": str(job.public_id), "bulk_action": job.action},
    ):
        yield


def _process(job: SalesBulkJob, row_id: int) -> None:
    """One row, in one transaction (row lock, action, outcome)."""
    act = ACTIONS[SalesBulkAction(job.action)]
    with transaction.atomic():
        row = (
            SalesBulkJobRow.objects.select_for_update()
            .select_related("organisation")
            .get(pk=row_id)
        )
        if row.outcome != RowOutcome.PENDING:
            return  # finished by an earlier attempt: never applied twice
        try:
            with transaction.atomic(), _attributed(job):
                result = act(row, job.created_by)
        except _Skip as skip:
            row.outcome, row.reason, row.message = RowOutcome.SKIPPED, skip.reason, ""
            row.message = reason_text(skip.reason)[:500]
            row.result = {}
        except (LedgerError, ValidationError) as refused:
            messages = getattr(refused, "messages", None) or [str(refused)]
            row.outcome = RowOutcome.FAILED
            row.reason = str(getattr(refused, "code", "") or "refused")[:64]
            row.message = " ".join(str(m) for m in messages)[:500]
            row.result = {}
        except Exception as exc:  # noqa: BLE001 — one row's failure is its outcome
            row.outcome, row.reason = RowOutcome.FAILED, "error"
            row.message = reason_text("error")[:500]
            row.result = {"error": type(exc).__name__}
        else:
            row.outcome, row.reason, row.message, row.result = RowOutcome.SUCCEEDED, "", "", result
        row.processed_at = timezone.now()
        row.save(update_fields=["outcome", "reason", "message", "result", "processed_at"])


def execute(job: SalesBulkJob) -> dict[str, int]:
    """Run (or resume) ``job`` until every row has an outcome."""
    with org_context(job.organisation):
        SalesBulkJob.objects.filter(pk=job.pk, status=SalesBulkStatus.QUEUED).update(
            status=SalesBulkStatus.RUNNING, started_at=timezone.now()
        )
        job.refresh_from_db()
        pending = list(
            job.rows.filter(outcome=RowOutcome.PENDING)
            .order_by("position")
            .values_list("pk", flat=True)
        )
        done = job.total - len(pending)
        for row_id in pending:
            _process(job, row_id)
            done += 1
            if current_job() is not None:
                report_progress(done, job.total)
        SalesBulkJob.objects.filter(pk=job.pk).update(
            status=SalesBulkStatus.COMPLETED, finished_at=timezone.now(), updated_at=timezone.now()
        )
        job.refresh_from_db()
        return job.counts()


@org_job(name=JOB, queue=DEFAULT, max_retries=3, atomic=False)
def run_sales_bulk_job(*, org_id: str, bulk_job: str) -> dict[str, int]:
    job = SalesBulkJob._base_manager.select_related("organisation", "created_by").get(
        public_id=bulk_job
    )
    return execute(job)


# ---- the job's files ----------------------------------------------------------------------------

EXPORT_COLUMNS = (
    "number",
    "customer",
    "reference",
    "date",
    "due_date",
    "status",
    "currency",
    "total",
    "amount_due",
)


def export_csv(job: SalesBulkJob) -> tuple[bytes, str]:
    """The export action's CSV (one line per invoice exported) and its file name."""
    headers = [
        _("Number"),
        _("Customer"),
        _("Reference"),
        _("Date"),
        _("Due date"),
        _("Status"),
        _("Currency"),
        _("Total"),
        _("Amount due"),
    ]
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(headers)
    for row in job.rows.filter(outcome=RowOutcome.SUCCEEDED).order_by("position"):
        writer.writerow([str(row.result.get(column, "")) for column in EXPORT_COLUMNS])
    stamp = job.created_at.strftime("%Y-%m-%d")
    return ("﻿" + text.getvalue()).encode(), f"invoices-{stamp}.csv"


def print_pdf(job: SalesBulkJob) -> tuple[bytes, str]:
    """The print action's invoices joined into one PDF, in the order selected."""
    import pypdfium2 as pdfium

    from numo9.files.storage import open_object

    joined = pdfium.PdfDocument.new()
    for row in job.rows.filter(outcome=RowOutcome.SUCCEEDED).order_by("position"):
        with open_object(str(row.result["pdf"])) as handle:
            source = pdfium.PdfDocument(handle.read())
        joined.import_pages(source)
    out = io.BytesIO()
    joined.save(out)
    stamp = job.created_at.strftime("%Y-%m-%d")
    return out.getvalue(), f"invoices-{stamp}.pdf"


def results_csv(job: SalesBulkJob) -> bytes:
    """Every row with its outcome, reason and message — the job's downloadable result."""
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow([_("Invoice or customer"), _("Outcome"), _("Reason"), _("Message")])
    for row in job.rows.order_by("position"):
        writer.writerow([row.label, RowOutcome(row.outcome).label, row.reason, row.message])
    return ("﻿" + text.getvalue()).encode()
