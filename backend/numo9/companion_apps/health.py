"""Health of an installation (W-02-T16 basic state; T22 adds failure tracking and the owner
notification): ``healthy`` (recent successful calls), ``failing``, ``idle`` (no call yet) or
``suspended``."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from .models import AppInstallation, InstallStatus


def health_of(row: AppInstallation) -> dict[str, Any]:
    if row.status != InstallStatus.INSTALLED:
        state, message = "suspended", _("The app is switched off: its calls are refused.")
    elif row.failure_count >= 3:
        state = "failing"
        message = _("The app's last attempts failed. Check the errors below, then contact support.")
    elif row.last_call_at is None:
        state, message = "idle", _("The app hasn't called Numo9 yet.")
    else:
        state, message = "healthy", ""
    return {
        "state": state,
        "last_call_at": row.last_call_at,
        "last_success_at": row.last_success_at,
        "failure_count": row.failure_count,
        "failing_since": row.failing_since,
        "message": message,
    }
