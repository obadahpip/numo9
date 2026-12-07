"""Audit events of the UAT sheet (T-02): platform events (no organisation).

``uat.run.seeded`` (rows created / updated), ``uat.row.updated`` (status, tester, defect link,
blocked reason, notes — before / after), ``uat.evidence.added`` / ``uat.evidence.removed``,
``uat.run.signed``, ``uat.run.exported``, ``uat.results.attached`` (CI evidence pull).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from django.db import models


def log(
    action: str,
    obj: models.Model,
    *,
    user: Any = None,
    changes: Mapping[str, Any] | None = None,
    meta: Mapping[str, Any] | None = None,
) -> None:
    from numo9.audit.service import record

    record(action, obj=obj, organisation=None, changes=changes, meta=meta, actor=user)
