"""Tell the phone that captured a receipt when its reading finished (Y-02-T33).

A file sent from the Numo9 app arrives through a resumable upload session (Y-02-T32); after the
virus scan the E-05 reader reads it in the background (``tasks.read_document``). When that reading
ends, the person who uploaded it gets one notification — in the app and, with the app signed in on
a phone, a push (``notifications.push``): **"Receipt ready to review"**, or **"Receipt couldn't be
read"** when it failed. The link opens the capture item (``/o/<org>/purchases/capture/<item>``,
which the app routes to ``/captures/<item>``).

- Only uploads from an upload session (the app) notify; the web upload and the email inbox have
  their own inbox badges and are not pushed.
- Category *reminders*: in the app and on the phone by default, never by email; the person can turn
  it off in the notification preferences.
- Amount-free: the message names the file only (lock-screen privacy, Y-01-T26).
- Sent once per reading: a redelivered task skips an item already read (``read_document``), and a
  confirmed or dismissed item is never announced.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Q

from numo9.files.upload_session_models import UploadSession, UploadSessionStatus

from .models import ExtractionJob, JobStatus, ReviewStatus

READY = "capture.item.ready"
READ_FAILED = "capture.item.read_failed"


def capture_link(job: ExtractionJob) -> str:
    return f"/o/{job.organisation.public_id}/purchases/capture/{job.public_id}"


def uploader_of(job: ExtractionJob) -> Any:
    """The person whose app sent the document (the latest completed session), else None."""
    session = (
        UploadSession.objects.filter(
            Q(result=job.document) | Q(document=job.document),
            status=UploadSessionStatus.COMPLETED,
            deleted_at__isnull=True,
        )
        .select_related("uploaded_by")
        .order_by("-completed_at", "-pk")
        .first()
    )
    return session.uploaded_by if session is not None else None


def notify_reading_finished(job: ExtractionJob) -> bool:
    """Send "Receipt ready to review" / "couldn't be read" to the app that uploaded it."""
    from numo9.notifications.services import notify

    if job.review_status != ReviewStatus.PENDING:
        return False
    if job.status not in (JobStatus.DONE, JobStatus.FAILED):
        return False
    person = uploader_of(job)
    if person is None:
        return False
    notify(
        READY if job.status == JobStatus.DONE else READ_FAILED,
        [person],
        organisation=job.organisation,
        params={"name": job.document.name},
        link=capture_link(job),
    )
    return True
