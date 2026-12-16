"""Resumable upload sessions (Y-02-T32): a phone sends a file (≤ 25 MB) in parts straight to the
bucket — S3 multipart upload with a presigned URL per part — and resumes where it stopped.

1. ``open_session(user, filename, content_type, size, sha256, idempotency_key)`` — checks the name's
   type and the declared size with the A-06 rules (``services.check_name_and_size``: > 25 MB →
   413 ``files.too_large``), makes the ``Document`` (status ``uploading``, documents inbox) under
   the organisation's key prefix and starts the multipart upload. The same person sending the same
   idempotency key again gets the **same session** back (a retried request never makes a second
   upload); the same key with a different file is a 409 ``files.upload_session.key_reused``.
2. The phone ``PUT``s each part to its presigned URL (``part_urls``: valid ``PART_URL_SECONDS``,
   renewed by every read of the session); parts are ``PART_SIZE`` bytes (S3's 5 MiB minimum),
   the last one the rest.
3. ``describe(session)`` — what the bucket holds: every part done (number, size, ETag) and fresh
   URLs for the missing ones — the resume after a dropped connection.
4. ``complete(session)`` — all parts present (else 409 ``files.upload_session.incomplete`` naming
   the missing ones), the multipart upload is completed, the content's SHA-256 must equal the
   declared one (else the file is removed: 422 ``files.upload_session.checksum_mismatch``), then
   the A-06 finalisation (``services.finalize_upload``: real size ≤ 25 MB, type from the content,
   duplicate of an existing document, **virus scan** queued). A clean scan starts the **E-05
   reading** (``capture.tasks.queue_reading`` on ``scanning.ON_CLEAN``) for PDFs and images.
   Completing twice answers the first result (idempotent).

Sessions expire after ``SESSION_HOURS``: an expired open session is refused (410).
"""

from __future__ import annotations

import datetime as dt
import math
import re
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException

from numo9.audit.service import record
from numo9.i18n.errors import api_error, define
from numo9.tenancy.context import TenantContextMissing, current_org

from . import services, storage
from .models import MAX_FILE_SIZE, Document, DocumentSource, DocumentStatus
from .upload_session_models import UploadSession, UploadSessionStatus

PART_SIZE = 5 * 1024 * 1024
PART_URL_SECONDS = 15 * 60
SESSION_HOURS = 24
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

KEY_REUSED = define(
    "files.upload_session.key_reused",
    _("This upload key was already used for another file. Start a new upload."),
    status.HTTP_409_CONFLICT,
)
INCOMPLETE = define(
    "files.upload_session.incomplete",
    _("Some parts of %(name)s haven't arrived yet: send them, then try again."),
    status.HTTP_409_CONFLICT,
)
CHECKSUM_MISMATCH = define(
    "files.upload_session.checksum_mismatch",
    _("%(name)s arrived damaged (its checksum doesn't match). Upload it again."),
    status.HTTP_422_UNPROCESSABLE_ENTITY,
)
EXPIRED = define(
    "files.upload_session.expired",
    _("This upload expired. Upload %(name)s again."),
    status.HTTP_410_GONE,
)
FAILED = define(
    "files.upload_session.failed",
    _("This upload of %(name)s failed. Upload it again."),
    status.HTTP_409_CONFLICT,
)


def _client() -> Any:
    return storage.client()


def _bucket() -> str:
    return str(storage.files_storage().bucket_name)


def _organisation() -> Any:
    organisation = current_org()
    if organisation is None:
        raise TenantContextMissing("Upload sessions need an active organisation.")
    return organisation


def part_count(size: int) -> int:
    return max(1, math.ceil(size / PART_SIZE))


def part_length(session: UploadSession, number: int) -> int:
    if number < session.part_count:
        return session.part_size
    return session.size - session.part_size * (session.part_count - 1)


# ---- open ----------------------------------------------------------------------------------------


def open_session(
    user: Any,
    *,
    filename: str,
    content_type: str,
    size: int,
    sha256: str,
    idempotency_key: str,
) -> tuple[UploadSession, bool]:
    """The session for this key (module docstring): ``(session, created)``."""
    organisation = _organisation()
    name = " ".join((filename or "").split())
    sha256 = sha256.lower()
    existing = UploadSession.objects.filter(
        uploaded_by=user, idempotency_key=idempotency_key
    ).first()
    if existing is not None:
        if (existing.filename, existing.size, existing.sha256) != (name, size, sha256):
            raise api_error(KEY_REUSED)
        return existing, False
    services.check_name_and_size(name, size)
    key = storage.new_key(organisation, name)
    started = _client().create_multipart_upload(
        Bucket=_bucket(), Key=key, ContentType=content_type or "application/octet-stream"
    )
    try:
        with transaction.atomic():
            session = _create(
                organisation,
                user,
                key,
                started["UploadId"],
                name,
                content_type,
                size,
                sha256,
                idempotency_key,
            )
    except IntegrityError:  # the same key sent twice at the same moment: the first one wins
        _client().abort_multipart_upload(Bucket=_bucket(), Key=key, UploadId=started["UploadId"])
        winner = UploadSession.objects.get(uploaded_by=user, idempotency_key=idempotency_key)
        if (winner.filename, winner.size, winner.sha256) != (name, size, sha256):
            raise api_error(KEY_REUSED) from None
        return winner, False
    return session, True


def _create(
    organisation: Any,
    user: Any,
    key: str,
    upload_id: str,
    name: str,
    content_type: str,
    size: int,
    sha256: str,
    idempotency_key: str,
) -> UploadSession:
    document = Document.objects.create(
        organisation=organisation,
        name=name,
        file_key=key,
        size=size,
        status=DocumentStatus.UPLOADING,
        source=DocumentSource.UPLOAD,
        created_by=user,
    )
    session: UploadSession = UploadSession.objects.create(
        organisation=organisation,
        document=document,
        idempotency_key=idempotency_key,
        filename=name,
        content_type=content_type,
        size=size,
        sha256=sha256,
        upload_id=upload_id,
        part_size=PART_SIZE,
        part_count=part_count(size),
        expires_at=timezone.now() + dt.timedelta(hours=SESSION_HOURS),
        uploaded_by=user,
        created_by=user,
    )
    return session


# ---- describe ------------------------------------------------------------------------------------


def uploaded_parts(session: UploadSession) -> dict[int, dict[str, Any]]:
    """The parts the bucket holds: number → {size, etag}."""
    found: dict[int, dict[str, Any]] = {}
    marker = 0
    while True:
        answer = _client().list_parts(
            Bucket=_bucket(),
            Key=session.document.file_key,
            UploadId=session.upload_id,
            PartNumberMarker=marker,
        )
        for part in answer.get("Parts", []):
            found[int(part["PartNumber"])] = {"size": int(part["Size"]), "etag": part["ETag"]}
        if not answer.get("IsTruncated"):
            return found
        marker = int(answer["NextPartNumberMarker"])


def part_url(session: UploadSession, number: int) -> str:
    url: str = _client().generate_presigned_url(
        "upload_part",
        Params={
            "Bucket": _bucket(),
            "Key": session.document.file_key,
            "UploadId": session.upload_id,
            "PartNumber": number,
        },
        ExpiresIn=PART_URL_SECONDS,
    )
    return url


def describe(session: UploadSession) -> dict[str, Any]:
    """The session as the app sees it: parts done and the URLs of the others."""
    open_ = session.status == UploadSessionStatus.OPEN and not _expired(session)
    done = uploaded_parts(session) if open_ else {}
    url_expiry = timezone.now() + dt.timedelta(seconds=PART_URL_SECONDS)
    parts = []
    for number in range(1, session.part_count + 1):
        part = done.get(number)
        complete = part is not None and part["size"] == part_length(session, number)
        parts.append(
            {
                "number": number,
                "size": part_length(session, number),
                "done": complete or session.status == UploadSessionStatus.COMPLETED,
                "url": part_url(session, number) if open_ and not complete else None,
            }
        )
    result = session.result
    return {
        "id": str(session.public_id),
        "status": "expired" if _expired(session) else session.status,
        "filename": session.filename,
        "content_type": session.content_type,
        "size": session.size,
        "sha256": session.sha256,
        "idempotency_key": session.idempotency_key,
        "part_size": session.part_size,
        "part_count": session.part_count,
        "parts": parts,
        "parts_done": sum(1 for p in parts if p["done"]),
        "urls_expire_at": url_expiry.isoformat() if open_ else None,
        "expires_at": session.expires_at.isoformat(),
        "max_size": MAX_FILE_SIZE,
        "error_code": session.error_code or None,
        "document": None
        if result is None
        else {
            "id": str(result.public_id),
            "name": result.name,
            "status": result.status,
            "duplicate": result.pk != session.document_id,
        },
    }


def _expired(session: UploadSession) -> bool:
    return session.status == UploadSessionStatus.OPEN and session.expires_at <= timezone.now()


# ---- complete ------------------------------------------------------------------------------------


def _code_of(exc: Exception) -> str:
    codes = exc.get_codes() if isinstance(exc, APIException) else None
    return (codes if isinstance(codes, str) else "files.upload_session.failed")[:80]


def _fail(session: UploadSession, code: str) -> None:
    session.status = UploadSessionStatus.FAILED
    session.error_code = code
    session.save(update_fields=["status", "error_code", "updated_at"])


def complete(session: UploadSession) -> UploadSession:
    """Finish the upload (module docstring); idempotent."""
    with transaction.atomic():
        locked: UploadSession = (
            UploadSession.objects.select_for_update(of=("self",))
            .select_related("document", "result")
            .get(pk=session.pk)
        )
        if locked.status == UploadSessionStatus.COMPLETED:
            return locked
        if locked.status == UploadSessionStatus.FAILED:
            raise api_error(FAILED, name=locked.filename)
        if _expired(locked):
            raise api_error(EXPIRED, name=locked.filename)
        document = locked.document
        done = uploaded_parts(locked)
        missing = [
            n
            for n in range(1, locked.part_count + 1)
            if n not in done or done[n]["size"] != part_length(locked, n)
        ]
        if missing:
            error = api_error(INCOMPLETE, name=locked.filename)
            error.extra = {"missing_parts": missing}
            raise error
        _client().complete_multipart_upload(
            Bucket=_bucket(),
            Key=document.file_key,
            UploadId=locked.upload_id,
            MultipartUpload={
                "Parts": [
                    {"PartNumber": n, "ETag": done[n]["etag"]}
                    for n in range(1, locked.part_count + 1)
                ]
            },
        )
        if storage.sha256_of(document.file_key) != locked.sha256:
            storage.delete_object(document.file_key)
            document.soft_delete()
            _fail(locked, CHECKSUM_MISMATCH.code)
            failure = api_error(CHECKSUM_MISMATCH, name=locked.filename)
        else:
            failure = None
    if failure is not None:  # the failed state is saved; the error answers after the commit
        raise failure
    try:  # the A-06 finalisation removes a refused file itself
        shown = services.finalize_upload(document)
    except Exception as exc:
        _fail(locked, _code_of(exc))
        raise
    with transaction.atomic():
        locked.result = shown
        locked.status = UploadSessionStatus.COMPLETED
        locked.completed_at = timezone.now()
        locked.save(update_fields=["result", "status", "completed_at", "updated_at"])
        record(
            "files.upload_session.completed",
            obj=shown,
            meta={"session": str(locked.public_id), "size": locked.size, "channel": "mobile"},
        )
    return locked
