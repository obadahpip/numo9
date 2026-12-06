"""Audit viewer labels and scope of the EFT events (N-06-T08).

- ``eft.file.generated`` — a file was written (originator, file creation number, payments, total,
  checksum, source; never an account number);
- ``eft.file.superseded`` — a file was replaced by a new one of the same source (reason);
- ``eft.file.downloaded`` — someone downloaded the file (it holds the payees' bank numbers).

Originator changes are the generic field diff of ``EFTOriginator`` (encrypted values masked).
``?scope=eft`` lists both records' history.
"""

from __future__ import annotations

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

ACTIONS: dict[str, Promise] = {
    "eft.file.generated": _("Direct-deposit / EFT file created"),
    "eft.file.superseded": _("EFT file replaced by a new one"),
    "eft.file.downloaded": _("EFT file downloaded"),
}

SCOPE_TYPES: tuple[str, ...] = ("eft.EFTOriginator", "eft.EFTFile")
