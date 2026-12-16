"""GitHub label names the support app writes and reads (T-05H-T04/T05/T06).

They are defined, with colours and descriptions, in ``.github/labels.yml`` (synced by
``tools/ci/github_hypercare.py``); CI checks that every name below exists there.
"""

from __future__ import annotations

SEVERITY = {"sev-1": "sev-1", "sev-2": "sev-2", "sev-3": "sev-3", "sev-4": "sev-4"}
KIND = {
    "defect": "type/defect",
    "request": "type/request",
    "warranty_adjustment": "warranty-adjustment",
    "change_request": "change-request",
    "statutory_update": "statutory-update",
    "account_deletion": "account-deletion",
}
SOURCE_IN_APP = "source/in-app"
#: Reporter-facing status from labels; a closed issue is "closed" whatever its labels.
STATUS = {
    "status/acknowledged": "acknowledged",
    "status/in-progress": "in_progress",
    "status/fix-released": "fix_released",
}
MODULE_PREFIX = "module/"

ALL = frozenset({*SEVERITY.values(), *KIND.values(), SOURCE_IN_APP, *STATUS})
