"""Checks of an uploaded Excel file before it is imported (L-04-T06): A-06's rules and a virus scan.

``check_xlsx_upload(name, size)`` before reading and ``check_xlsx_content(name, data)`` after:

1. **A-06 limits** (``numo9.files.services.check_name_and_size``): a known file type, not empty,
   at most **25 MB** — refused with A-06's own messages (``files.too_large`` 413: "… is 26.2 MB;
   files are limited to 25 MB. Split or compress it and try again.", ``files.empty``…);
2. an **Excel workbook** by name (``.xlsx``; 415 ``sheets.import.not_xlsx``) and by content —
   A-06's libmagic detection (``numo9.files.filetypes.detect``: an Office Open XML package with
   an ``xl/`` part), so a renamed ZIP or text file is refused (415 ``files.type_mismatch``);
3. the **virus-scan hook** (``SCAN_HOOKS``; by default A-06's ClamAV client
   ``numo9.files.clamav.scan``): an infected file is refused (422 ``sheets.import.infected``,
   naming the signature) and nothing is stored; when the scanner can't be reached the import is
   refused for now (503 ``sheets.import.scan_unavailable``) — a file is never imported unscanned.
"""

from __future__ import annotations

from collections.abc import Callable

from django.utils.translation import gettext as _
from rest_framework import status
from rest_framework.exceptions import APIException

from numo9.files import clamav
from numo9.files.filetypes import detect, extension_of
from numo9.files.services import check_name_and_size
from numo9.i18n import errors
from numo9.i18n.errors import api_error

ScanHook = Callable[[bytes], clamav.ScanResult]


class ImportRefused(APIException):
    def __init__(self, code: str, detail: str, status_code: int) -> None:
        self.status_code = status_code
        super().__init__(detail={"code": code, "detail": detail})


def _clamav(data: bytes) -> clamav.ScanResult:
    return clamav.scan([data])


#: Scanners run on every imported file, in order (A-06's ClamAV by default).
SCAN_HOOKS: list[ScanHook] = [_clamav]


def check_xlsx_upload(name: str, size: int) -> None:
    """Steps 1 and 2 by name and declared size (module docstring)."""
    check_name_and_size(name, size)
    if extension_of(name) != "xlsx":
        raise ImportRefused(
            "sheets.import.not_xlsx",
            _("%(name)s isn't an Excel workbook: choose an .xlsx file.") % {"name": name},
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        )


def check_xlsx_content(name: str, data: bytes) -> None:
    """Steps 1–3 on the bytes received (module docstring)."""
    check_xlsx_upload(name, len(data))
    found = detect(name, data)
    if not found.ok:
        raise api_error(errors.FILES_TYPE_MISMATCH, name=name, detected=found.detected)
    for hook in SCAN_HOOKS:
        try:
            result = hook(data)
        except clamav.ScannerUnavailable:
            raise ImportRefused(
                "sheets.import.scan_unavailable",
                _(
                    "%(name)s can't be checked for viruses right now, so it wasn't imported. "
                    "Try again in a few minutes."
                )
                % {"name": name},
                status.HTTP_503_SERVICE_UNAVAILABLE,
            ) from None
        if not result.clean:
            raise ImportRefused(
                "sheets.import.infected",
                _("%(name)s contains a virus (%(signature)s) and wasn't imported.")
                % {"name": name, "signature": result.signature or "?"},
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
