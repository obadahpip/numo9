"""Pay stub email (N-05-T05): each ready stub is emailed to its employee **once**.

``email_stub(stub)`` — under a row lock on the stub:

1. nothing is sent for a stub that isn't ready and current, that was already emailed
   (``emailed_at`` set — "email sent once per stub"; a retried job, a second ``finish`` or a
   re-delivered Celery callback never sends it twice) or whose employee has no email address
   (the stub stays in self-service, M-06);
2. the ``email/pay_stub`` template is rendered in the **stub's language** — the employee's
   language when the stub was made (gap 42: a French-speaking employee gets the French email),
   with the organisation's branding (A-07 ``render_email``);
3. ``queue_email`` logs it and sends it once the transaction commits, **from the organisation's
   verified sending domain** (``domains.sender_for``: otherwise Numo9's address with Reply-To the
   organisation), the stub's PDF attached from A-06 storage (never copied into the log), the
   linked sign-in as recipient, ``kind`` ``payroll.pay_stub`` and the stub in the metadata;
4. ``emailed_at`` / ``email`` are stored on the stub.

A re-issued stub (N-05-T10) is a new version, so it is emailed again, saying it replaces the
earlier one and why. ``email_batch(batch)`` emails every ready current stub of a generation; the
generation's ``finish`` calls it (``numo9.payroll.stubs.finish``).

The email links to the stub in self-service (``/o/<org>/me/pay?stub=<line>``) when the employee
has a self-service sign-in.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context

from .models import PayStub, PayStubBatch, PayStubStatus

EMAIL_KIND = "payroll.pay_stub"
TEMPLATE = "pay_stub"


def self_service_link(stub: PayStub) -> str:
    """The stub in the employee's self-service (absolute URL)."""
    line = stub.line
    return f"{settings.FRONTEND_URL}/o/{stub.organisation.public_id}/me/pay?stub={line.public_id}"


def _context(stub: PayStub, language: str) -> dict[str, Any]:
    from numo9.documents.formatting import format_date
    from numo9.people.worker_users import user_of

    worker, run = stub.worker, stub.run
    replaces = stub.replaces
    return {
        "first_name": worker.preferred_name or worker.legal_first_name,
        "pay_date": format_date(run.pay_date, language),
        "period_start": format_date(run.period_start, language),
        "period_end": format_date(run.period_end, language),
        "version": stub.version,
        "reissued": stub.version > 1,
        "replaces": replaces.version if replaces is not None else None,
        "reason": stub.reason,
        "link": self_service_link(stub) if user_of(worker) is not None else "",
        "file_name": stub.file_name,
    }


def email_stub(stub: PayStub) -> Any:
    """Email one stub to its employee (module docstring); the ``EmailMessage`` or ``None``."""
    from numo9.notifications.mail import queue_email
    from numo9.notifications.templating import render_email
    from numo9.people.worker_users import user_of

    organisation = stub.organisation
    with org_context(organisation), transaction.atomic():
        row: PayStub | None = (
            PayStub.objects.select_for_update(of=("self",))
            .select_related("worker", "run", "line", "replaces", "organisation")
            .filter(pk=stub.pk)
            .first()
        )
        if (
            row is None
            or row.emailed_at is not None
            or row.status != PayStubStatus.READY
            or not row.is_current
            or not row.file_key
        ):
            return None
        address = (row.worker.email or "").strip()
        if not address:
            return None
        language = row.language or "en-ca"
        email = render_email(
            TEMPLATE, _context(row, language), language=language, organisation=organisation
        )
        message = queue_email(
            address,
            email.subject,
            email.text,
            html=email.html,
            organisation=organisation,
            recipient=user_of(row.worker),
            kind=EMAIL_KIND,
            language=email.language,
            metadata={"pay_stub": str(row.public_id), "version": row.version},
            attachments=[
                {"key": row.file_key, "filename": row.file_name, "content_type": "application/pdf"}
            ],
        )
        row.emailed_at = timezone.now()
        row.email = message
        row.save(update_fields=["emailed_at", "email", "updated_at"])
        stub.emailed_at, stub.email = row.emailed_at, message
        return message


def email_batch(batch: PayStubBatch) -> int:
    """Email the ready, current, not yet emailed stubs of a generation; how many were queued."""
    with org_context(batch.organisation):
        ids = list(
            batch.stubs.filter(status=PayStubStatus.READY, is_current=True, emailed_at__isnull=True)
            .order_by("id")
            .values_list("pk", flat=True)
        )
        rows = list(PayStub.objects.filter(pk__in=ids).select_related("organisation"))
    sent = 0
    for row in rows:
        if email_stub(row) is not None:
            sent += 1
    return sent


__all__ = ["EMAIL_KIND", "email_batch", "email_stub", "self_service_link"]
