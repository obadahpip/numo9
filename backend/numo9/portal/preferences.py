"""Notification preferences per portal user and event type (O-05-T17).

Every A-07 event and direct email is mapped to a portal **event type** (``event_type_of``):

=====================  ===============================================================
Event type             Events / email kinds
=====================  ===============================================================
``messages``           ``portal.message`` (O-05-T10)
``signatures``         ``practice.engagement.signature`` (O-02: letter waiting)
``document_requests``  ``practice.request.*`` (O-03: request sent, reminders)
``tax_payments``       ``tax.*``, ``taxpayments.*``, ``remittances.*`` (deadlines, payments)
``subscription``       ``billing.*``, ``trial.*`` (U-04 / U-05)
``approvals``          any other event of the A-07 *approvals* category
=====================  ===============================================================

``preferences(user)`` lists the six types with their in-app and email choice (default: both on);
``set_preference(user, type, in_app=, email=)`` changes one (audited ``portal.preference.changed``).
``hook`` is registered in ``notifications.services.PREFERENCE_HOOKS``: a type turned off for a
channel turns that channel off for its events — **opt-out respected** — on top of the A-07
categories (mandatory events — security, failed payments — always arrive).
"""

from __future__ import annotations

from typing import Any

from numo9.tenancy.context import org_context

from .models import PortalEventType, PortalNotificationPreference

T = PortalEventType
PREFIXES: tuple[tuple[str, str], ...] = (
    ("portal.message", T.MESSAGES),
    ("practice.engagement.signature", T.SIGNATURES),
    ("practice.request.", T.DOCUMENT_REQUESTS),
    ("taxpayments.", T.TAX_PAYMENTS),
    ("tax.", T.TAX_PAYMENTS),
    ("remittances.", T.TAX_PAYMENTS),
    ("billing.", T.SUBSCRIPTION),
    ("trial.", T.SUBSCRIPTION),
)


def event_type_of(event_key: str) -> str | None:
    for prefix, kind in PREFIXES:
        if event_key == prefix or event_key.startswith(prefix):
            return str(kind)
    from numo9.notifications.events import UnknownEvent, get_event
    from numo9.notifications.models import NotificationCategory

    try:
        event = get_event(event_key)
    except UnknownEvent:
        return None
    return str(T.APPROVALS) if event.category == NotificationCategory.APPROVALS else None


def preferences(user: Any, organisation: Any) -> list[dict[str, Any]]:
    with org_context(organisation):
        rows = {
            r.event_type: r
            for r in PortalNotificationPreference.objects.filter(user=user, deleted_at__isnull=True)
        }
    out = []
    for kind in T:
        row = rows.get(kind.value)
        out.append(
            {
                "event_type": kind.value,
                "label": str(kind.label),
                "in_app": row.in_app if row else True,
                "email": row.email if row else True,
            }
        )
    return out


def set_preference(
    user: Any,
    organisation: Any,
    event_type: str,
    *,
    in_app: bool | None = None,
    email: bool | None = None,
) -> dict[str, Any]:
    from numo9.audit.service import record

    if event_type not in T.values:
        raise ValueError(event_type)
    with org_context(organisation):
        row, _created = PortalNotificationPreference.objects.get_or_create(
            user=user,
            event_type=event_type,
            deleted_at__isnull=True,
            defaults={"organisation": organisation, "created_by": user},
        )
        before = {"in_app": row.in_app, "email": row.email}
        if in_app is not None:
            row.in_app = in_app
        if email is not None:
            row.email = email
        row.save()
        record(
            "portal.preference.changed",
            obj=row,
            organisation=organisation,
            changes={
                name: [before[name], getattr(row, name)]
                for name in ("in_app", "email")
                if before[name] != getattr(row, name)
            },
            actor=user,
        )
    return next(p for p in preferences(user, organisation) if p["event_type"] == event_type)


def hook(user: Any, event_key: str, channel: str, organisation: Any) -> bool | None:
    kind = event_type_of(event_key)
    if kind is None or organisation is None or getattr(user, "pk", None) is None:
        return None
    with org_context(organisation):
        row = PortalNotificationPreference.objects.filter(
            user=user, event_type=kind, deleted_at__isnull=True
        ).first()
    if row is None:
        return None
    if channel == "in_app":
        return bool(row.in_app)
    if channel == "email":
        return bool(row.email)
    return None


def register() -> None:
    from numo9.notifications.services import PREFERENCE_HOOKS

    if hook not in PREFERENCE_HOOKS:
        PREFERENCE_HOOKS.append(hook)
