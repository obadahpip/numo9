"""Uploading Xero export files to a batch (T-01-T08).

``add_file(batch, name, data, user=…)`` checks and stores one file, all or nothing:

1. the batch takes files — active and not importing or imported (``xero_import.batch.closed``);
2. **name and size**: a ``.csv`` or ``.xlsx`` file (``xero_import.file.type``), not empty
   (A-06 ``files.empty``), at most ``max_file_size()`` — 25 MB by default (the A-06 limit),
   raised for imports with ``settings.NUMO9_IMPORT_MAX_FILE_SIZE`` up to 100 MB
   (``xero_import.file.too_large``, 413);
3. **content** — A-06's detection (libmagic): a CSV must be text, an XLSX an Office Open XML
   package with an ``xl/`` part; a renamed file is refused (``files.type_mismatch``, 415);
4. **duplicate** — the same bytes (SHA-256) already in the batch: refused with "already
   uploaded" naming the first file (``xero_import.file.duplicate``, 409);
5. **virus scan** — ``SCAN_HOOKS`` (A-06's ClamAV client by default, the L-04 pattern): infected →
   ``xero_import.file.infected`` (422), scanner down → ``xero_import.file.scan_unavailable``
   (503); nothing is stored for a refused file;
6. stored in the A-06 files bucket under the organisation's prefix and recorded as an
   ``ImportFile`` (audited). Reading, type and date detection follow (T-01-T09 … T11).
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.exceptions import APIException

from numo9.files import clamav, storage
from numo9.files.filetypes import detect, extension_of
from numo9.files.models import MAX_FILE_SIZE
from numo9.files.services import human_size
from numo9.i18n import errors
from numo9.i18n.errors import api_error

from .models import BatchStatus, ImportBatch, ImportFile

#: Hard ceiling of the import setting (phase plan: "configurable to 100 MB for import").
IMPORT_SIZE_CEILING = 100 * 1024 * 1024
EXTENSIONS = frozenset({"csv", "xlsx"})
#: Statuses in which files can still be added or replaced.
OPEN_STATUSES = frozenset(
    {BatchStatus.DRAFT, BatchStatus.CHECKED, BatchStatus.MAPPED, BatchStatus.DRY_RUN}
)

ScanHook = Callable[[bytes], clamav.ScanResult]


class UploadRefused(APIException):
    def __init__(self, code: str, detail: str, status_code: int, **params: Any) -> None:
        self.status_code = status_code
        self.code = code
        self.params = params
        super().__init__(detail={"code": code, "detail": detail, **params})


def _clamav(data: bytes) -> clamav.ScanResult:
    return clamav.scan([data])


#: Scanners run on every uploaded file, in order (A-06's ClamAV by default).
SCAN_HOOKS: list[ScanHook] = [_clamav]


def max_file_size() -> int:
    configured = int(getattr(settings, "NUMO9_IMPORT_MAX_FILE_SIZE", MAX_FILE_SIZE))
    return max(1, min(configured, IMPORT_SIZE_CEILING))


def check_batch_open(batch: ImportBatch) -> None:
    if not batch.is_active or batch.status not in OPEN_STATUSES:
        raise UploadRefused(
            "xero_import.batch.closed",
            _("This import is %(status)s: files can't be added to it any more.")
            % {"status": batch.get_status_display().lower()},
            status.HTTP_409_CONFLICT,
        )


def check_name_and_size(name: str, size: int) -> None:
    if extension_of(name) not in EXTENSIONS:
        raise UploadRefused(
            "xero_import.file.type",
            _("%(name)s isn't a CSV or Excel file: export it from Xero as CSV or XLSX.")
            % {"name": name},
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )
    if size <= 0:
        raise api_error(errors.FILES_EMPTY, name=name)
    limit = max_file_size()
    if size > limit:
        raise UploadRefused(
            "xero_import.file.too_large",
            _(
                "%(name)s is %(size)s; import files are limited to %(limit)s. Export a shorter "
                "date range and upload the files one after the other."
            )
            % {"name": name, "size": human_size(size), "limit": human_size(limit)},
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )


def scan(name: str, data: bytes) -> None:
    for hook in SCAN_HOOKS:
        try:
            result = hook(data)
        except clamav.ScannerUnavailable:
            raise UploadRefused(
                "xero_import.file.scan_unavailable",
                _(
                    "%(name)s can't be checked for viruses right now, so it wasn't uploaded. "
                    "Try again in a few minutes."
                )
                % {"name": name},
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from None
        if not result.clean:
            raise UploadRefused(
                "xero_import.file.infected",
                _("%(name)s contains a virus (%(signature)s) and wasn't uploaded.")
                % {"name": name, "signature": result.signature or "?"},
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )


def duplicate_of(batch: ImportBatch, sha256: str) -> ImportFile | None:
    found: ImportFile | None = ImportFile.objects.filter(
        batch=batch, sha256=sha256, deleted_at__isnull=True
    ).first()
    return found


def add_file(batch: ImportBatch, name: str, data: bytes, *, user: Any = None) -> ImportFile:
    name = " ".join((name or "").split()) or "export.csv"
    check_batch_open(batch)
    check_name_and_size(name, len(data))
    found = detect(name, data)
    if not found.ok:
        raise api_error(errors.FILES_TYPE_MISMATCH, name=name, detected=found.detected)
    sha256 = hashlib.sha256(data).hexdigest()
    existing = duplicate_of(batch, sha256)
    if existing is not None:
        raise UploadRefused(
            "xero_import.file.duplicate",
            _("%(name)s is already uploaded to this import (as %(first)s).")
            % {"name": name, "first": existing.name},
            status.HTTP_409_CONFLICT,
            file=str(existing.public_id),
        )
    scan(name, data)
    key = storage.new_key(batch.organisation, name)
    storage.put_bytes(key, data, found.stored_type)
    try:
        with transaction.atomic():
            file: ImportFile = ImportFile.objects.create(
                organisation=batch.organisation,
                batch=batch,
                name=name,
                file_key=key,
                size=len(data),
                mime=found.stored_type,
                sha256=sha256,
                created_by=user if getattr(user, "pk", None) else None,
            )
    except Exception:
        storage.delete_object(key)
        raise
    return file


def read_bytes(file: ImportFile) -> bytes:
    data: bytes = storage.open_object(file.file_key).read()
    return data
