"""Audit viewer labels and scope of Records of Employment (N-09-T11, A-04).

ROEs are ``AuditedModel``s: creation, every change of blocks or status (ready, submitted with its
serial number, amended) and deletion are recorded as ``roe.roe.created`` / ``.updated`` /
``.deleted`` with their field diffs (text scrubbed of SIN / bank shapes). The export writes
``roe.roe.exported`` (format, file name, count — never block values or the SIN). ``ACTIONS`` and
``SCOPE_TYPES`` are registered in ``RoeConfig.ready``: labelled events and ``?scope=roe`` in the
audit viewer.
"""

from __future__ import annotations

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

ACTIONS: dict[str, Promise] = {
    "roe.roe.created": _("Record of Employment started"),
    "roe.roe.updated": _("Record of Employment changed"),
    "roe.roe.deleted": _("Record of Employment removed"),
    "roe.roe.exported": _("Record of Employment exported for ROE Web"),
}

SCOPE_TYPES: tuple[str, ...] = ("roe.ROE",)
