"""Health of companion-app installations (W-02-T22, Phase 8 [EXTRA] "app health status").

Tracked as calls happen, never by polling:

- every public API call of an installation token (``requestlog.AFTER_RECORD``) updates
  ``last_call_at``; a success (< 400, or 404 / 409 — the app asked about something absent or
  stale, which is not the app failing) resets the failure counter and sets ``last_success_at``;
  any other answer (401, 402, 403, 5xx…) counts a consecutive failure;
- every webhook delivery attempt to the installation's endpoints (``delivery.AFTER_ATTEMPT``)
  is read through the endpoint's own consecutive-failure counter (W-01-T24).

``FAILING_AFTER`` (3) consecutive failures of either kind make the installation **failing**:
the activity tab shows a red health banner with the fix, and the organisation's owners and
admins get one notification (A-07 ``companion_apps.app_failing``, in-app and email) — again only
after the installation has recovered and failed anew.

``health_of(installation)`` — ``suspended`` / ``failing`` / ``idle`` (no call yet) / ``healthy``.
"""

from __future__ import annotations

from typing import Any

from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

from .models import AppInstallation, InstallationWebhook, InstallStatus

FAILING_AFTER = 3
FAILING_EVENT = "companion_apps.app_failing"
NOT_FAILURES = frozenset({404, 409})

register_event(
    FAILING_EVENT, NotificationCategory.SYSTEM, title_key="notifications.companion_apps.failing"
)
register_text(
    "notifications.companion_apps.failing",
    _lazy("%(app)s is failing"),
    _lazy(
        "The last %(count)s attempts of %(app)s failed (last: %(last)s). Open Settings › Numo9 "
        "apps › %(app)s › Activity to see the errors; if it continues, contact Numo9 support."
    ),
)


def _webhook_failures(row: AppInstallation) -> int:
    counts = InstallationWebhook._base_manager.filter(installation=row).values_list(
        "endpoint__failure_count", flat=True
    )
    return max(counts, default=0)


def health_of(row: AppInstallation) -> dict[str, Any]:
    failures = max(row.failure_count, _webhook_failures(row))
    if row.status != InstallStatus.INSTALLED:
        state, message = "suspended", _("The app is switched off: its calls are refused.")
    elif failures >= FAILING_AFTER:
        state = "failing"
        message = _(
            "The app's last attempts failed. Review the errors below; if it continues, contact "
            "Numo9 support."
        )
    elif row.last_call_at is None:
        state, message = "idle", _("The app hasn't called Numo9 yet.")
    else:
        state, message = "healthy", ""
    return {
        "state": state,
        "last_call_at": row.last_call_at,
        "last_success_at": row.last_success_at,
        "failure_count": failures,
        "failing_since": row.failing_since,
        "message": message,
    }


def _notify(row: AppInstallation, count: int, last: str) -> None:
    from numo9.notifications.services import notify
    from numo9.public_api.health import recipients

    people = recipients(row.organisation)
    if people:
        notify(
            FAILING_EVENT,
            people,
            organisation=row.organisation,
            params={"app": row.app.display_name(), "count": count, "last": last},
            link=f"/o/{row.organisation.public_id}/settings/apps/{row.app.key}?tab=activity",
        )
    AppInstallation._base_manager.filter(pk=row.pk).update(notified_at=timezone.now())


def after_call(principal: Any, status_code: int) -> None:
    from .enforcement import installation_of

    row = installation_of(principal)
    if row is None:
        return
    now = timezone.now()
    rows = AppInstallation._base_manager.filter(pk=row.pk)
    if status_code < 400 or status_code in NOT_FAILURES:
        rows.update(
            last_call_at=now,
            last_success_at=now,
            failure_count=0,
            failing_since=None,
            notified_at=None,
        )
        return
    rows.update(last_call_at=now, failure_count=F("failure_count") + 1)
    rows.filter(failing_since__isnull=True).update(failing_since=now)
    fresh = rows.select_related("app", "organisation").first()
    if fresh and fresh.failure_count >= FAILING_AFTER and fresh.notified_at is None:
        _notify(fresh, fresh.failure_count, str(status_code))


def after_attempt(endpoint: Any, now: Any) -> None:
    binding = (
        InstallationWebhook._base_manager.select_related(
            "installation", "installation__app", "installation__organisation"
        )
        .filter(endpoint_id=endpoint.pk)
        .first()
    )
    if binding is None:
        return
    row = binding.installation
    if endpoint.failure_count == 0:
        if row.failure_count == 0:
            AppInstallation._base_manager.filter(pk=row.pk).update(notified_at=None)
        return
    if endpoint.failure_count >= FAILING_AFTER and row.notified_at is None:
        _notify(row, endpoint.failure_count, _("webhook delivery"))


def install() -> None:
    from numo9.public_api.delivery import AFTER_ATTEMPT
    from numo9.public_api.requestlog import AFTER_RECORD

    if after_call not in AFTER_RECORD:
        AFTER_RECORD.append(after_call)
    if after_attempt not in AFTER_ATTEMPT:
        AFTER_ATTEMPT.append(after_attempt)
