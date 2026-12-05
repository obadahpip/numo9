"""Sign-off of a working paper (L-03-T05): Prepared by, then Reviewed by someone else.

- ``sign_off(workbook, role, user)`` — ``prepared``: the workbook isn't prepared yet;
  ``reviewed``: it is prepared, not reviewed yet, and the reviewer **isn't the preparer**
  (``sheets.signoff.self_review``, also a database check). Each sign-off stores the person and
  the time on the workbook (audited) and a snapshot version (``numo9.sheets.versions``) — what
  the person signed;
- ``clear_signoffs(workbook, user)`` — any change after a sign-off (a cell saved, a tab added,
  renamed, moved or deleted) clears both: the reviewer saw another sheet. Returns whether there
  was something to clear.

A read-only workbook (deleted, or its period locked — L-03-T06) can't be signed off.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .locking import assert_unlocked
from .models import SheetsError, VersionReason, Workbook

ROLES = ("prepared", "reviewed")


def signoffs(workbook: Workbook) -> dict[str, Any]:
    """``{"prepared": {by, at} | None, "reviewed": …}`` for the API."""

    def person(user: Any) -> str:
        return str(getattr(user, "name", "") or getattr(user, "email", "") or "")

    found: dict[str, Any] = {}
    for role in ROLES:
        at = getattr(workbook, f"{role}_at")
        who = getattr(workbook, f"{role}_by")
        found[role] = {"by": person(who), "at": at} if at else None
    return found


def sign_off(workbook: Workbook, role: str, user: Any, *, read_only: bool = False) -> Workbook:
    """Sign ``workbook`` off as ``role`` (module docstring)."""
    from .versions import snapshot

    if role not in ROLES:
        raise SheetsError.on("role", _("Sign off as prepared or reviewed."), "sheets.signoff.role")
    if user is None or not getattr(user, "is_authenticated", False):
        raise SheetsError.on("role", _("Sign in to sign off."), "sheets.signoff.anonymous")
    with transaction.atomic():
        locked = Workbook._base_manager.select_for_update().get(pk=workbook.pk)
        if read_only or locked.read_only:
            raise SheetsError.on("role", _("This sheet is read-only."), "sheets.workbook.read_only")
        assert_unlocked(locked, user)  # L-03-T06
        if role == "prepared":
            if locked.prepared_at is not None:
                raise SheetsError.on(
                    "role", _("This sheet is already prepared."), "sheets.signoff.already"
                )
            locked.prepared_by, locked.prepared_at = user, timezone.now()
        else:
            if locked.prepared_at is None:
                raise SheetsError.on(
                    "role",
                    _("Prepare the sheet before it's reviewed."),
                    "sheets.signoff.not_prepared",
                )
            if locked.reviewed_at is not None:
                raise SheetsError.on(
                    "role", _("This sheet is already reviewed."), "sheets.signoff.already"
                )
            if locked.prepared_by_id == user.pk:
                raise SheetsError.on(
                    "role",
                    _("You prepared this sheet: someone else has to review it."),
                    "sheets.signoff.self_review",
                )
            locked.reviewed_by, locked.reviewed_at = user, timezone.now()
        locked.save()
        snapshot(
            locked,
            VersionReason.PREPARED if role == "prepared" else VersionReason.REVIEWED,
            user=user,
        )
    workbook.refresh_from_db()
    return workbook


def clear_signoffs(workbook: Workbook, user: Any = None) -> bool:
    """Clear both sign-offs after a change (module docstring)."""
    fresh = Workbook._base_manager.filter(pk=workbook.pk).only("prepared_at").first()
    if fresh is None or fresh.prepared_at is None:
        return False
    locked = Workbook._base_manager.get(pk=workbook.pk)
    locked.prepared_by = locked.prepared_at = None
    locked.reviewed_by = locked.reviewed_at = None
    locked.updated_by = user
    locked.save()
    for name in ("prepared_by", "prepared_at", "reviewed_by", "reviewed_at"):
        setattr(workbook, name, None)
    return True
