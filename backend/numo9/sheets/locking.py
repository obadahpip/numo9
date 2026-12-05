"""Period lock of working papers (L-03-T06): a sheet of a locked GL period is read-only.

``period_lock(workbook, user)`` → ``None`` or ``{kind, date, message, …}``: the sheet's
**period end** is covered by the general-ledger lock date for this person (A-05:
``numo9.orgsettings.locks.check_lock`` — an *advisers only* lock lets advisers through) or by a
closed period (C-06 year-end close, ``numo9.ledger.periods.closed_period``). A sheet without a
period end is never locked.

While locked, every change is refused with 409 ``sheets.workbook.locked`` and the reason with the
hint — cells, tabs, the name or period, sign-offs and deletion; reading, copying, versions and
restoring as a copy stay available. Editing it again needs the GL period unlocked.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from .models import SheetsError, Workbook

LOCKED = "sheets.workbook.locked"


def period_lock(workbook: Workbook, user: Any = None) -> dict[str, Any] | None:
    """The lock that makes ``workbook`` read-only for ``user``, or None (module docstring)."""
    if workbook.period_end is None:
        return None
    from numo9.ledger.periods import closed_period
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockModule

    organisation = workbook.organisation
    violation = check_lock(organisation, LockModule.GL, workbook.period_end, user)
    if violation is not None:
        return {
            "kind": "lock",
            "module": violation.module,
            "level": violation.level,
            "date": violation.date.isoformat(),
            "message": violation.message(),
        }
    period = closed_period(organisation, workbook.period_end)
    if period is not None:
        return {"kind": "closed", **period.as_dict(), "message": period.message()}
    return None


def assert_unlocked(workbook: Workbook, user: Any = None) -> None:
    """Refuse a change to a sheet of a locked period (``sheets.workbook.locked``)."""
    lock = period_lock(workbook, user)
    if lock is not None:
        raise SheetsError.on(
            "period_end",
            _(
                "This sheet's period is locked, so it's read-only: %(reason)s To change it, "
                "unlock the period in Settings › Lock dates."
            )
            % {"reason": lock["message"]},
            LOCKED,
        )
