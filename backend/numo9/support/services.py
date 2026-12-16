"""Support request services (T-05H-T05): intake, PII scrubbing, the GitHub issue.

``create_request(user, …)`` stores the request first — scrubbed title and description, the
automatic context (route, organisation, the reporter's role keys there, app version, the last
API error reference, browser), the optional screenshot in A-06 storage — and audits it; then
``push(request)`` creates the GitHub issue with the proposed severity, kind and module labels.
When GitHub can't be reached the request stays ``pending`` (the reporter already has its number)
and ``push_pending()`` — the ``numo9.support.push_pending`` job, every 10 minutes — tries again.

The issue never carries the reporter's name or email: the reporter's public id, the organisation's
name and public id, and the scrubbed context only. Screenshots stay in Numo9 storage (the issue
says one exists; Console › Support shows it).
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from numo9.files.filetypes import detect
from numo9.files.storage import put_bytes
from numo9.i18n.errors import api_error
from numo9.tenancy.access import can_access
from numo9.tenancy.models import Organisation

from . import errors, labels
from .models import IMPACT_PROPOSAL, Kind, Severity, Source, Status, SupportRequest, SyncState
from .redaction import scrub_context, scrub_request_text
from .tracker import TrackerError, tracker

logger = logging.getLogger("numo9.support")

MAX_SCREENSHOT_BYTES = 5 * 1024 * 1024
SCREENSHOT_TYPES = frozenset({"image/png", "image/jpeg"})
MAX_PER_HOUR = 20
MAX_ATTEMPTS = 12
CONTEXT_KEYS = ("route", "app_version", "last_error_id", "user_agent", "locale", "viewport")


def _log(action: str, item: SupportRequest, user: Any = None, **meta: Any) -> None:
    from numo9.audit.service import record

    record(action, obj=item, organisation=None, meta=meta, actor=user)


def role_keys(user: Any, organisation: Organisation | None) -> list[str]:
    if organisation is None:
        return []
    from numo9.rbac.models import RoleAssignment
    from numo9.tenancy.models import OrganisationMember

    keys = set(
        RoleAssignment.objects.filter(user=user, organisation=organisation).values_list(
            "role__key", flat=True
        )
    )
    keys.update(
        OrganisationMember.objects.filter(user=user, organisation=organisation).values_list(
            "role", flat=True
        )
    )
    return sorted(keys)


def resolve_org(user: Any, org_id: Any) -> Organisation | None:
    """The organisation named by the context, when the reporter may access it (else refused)."""
    if not org_id:
        return None
    organisation = Organisation.objects.filter(public_id=org_id).first()
    if organisation is None or not can_access(user, organisation):
        raise api_error(errors.UNKNOWN_ORG)
    return organisation


def _check_screenshot(data: bytes, filename: str) -> str:
    if len(data) > MAX_SCREENSHOT_BYTES:
        raise api_error(errors.SCREENSHOT_TOO_LARGE)
    name = filename if "." in filename else f"{filename or 'screenshot'}.png"
    found = detect(name, data)
    if not found.ok or found.stored_type not in SCREENSHOT_TYPES:
        raise api_error(errors.SCREENSHOT_TYPE)
    return found.stored_type


def create_request(
    user: Any,
    *,
    impact: str,
    title: str,
    description: str = "",
    module: str = "",
    context: Mapping[str, Any] | None = None,
    org_id: Any = None,
    screenshot: bytes | None = None,
    screenshot_name: str = "",
) -> SupportRequest:
    since = timezone.now() - timedelta(hours=1)
    if SupportRequest.objects.filter(reporter=user, reported_at__gte=since).count() >= MAX_PER_HOUR:
        raise api_error(errors.TOO_MANY)
    organisation = resolve_org(user, org_id)
    shot_type = _check_screenshot(screenshot, screenshot_name) if screenshot else ""
    kind, severity = IMPACT_PROPOSAL[impact]
    given = {k: str(v)[:500] for k, v in (context or {}).items() if k in CONTEXT_KEYS and v}
    cleaned = scrub_context(given)
    cleaned["role"] = role_keys(user, organisation)
    with transaction.atomic():
        item = SupportRequest.objects.create(
            source=Source.IN_APP,
            reporter=user,
            organisation=organisation,
            kind=kind,
            impact=impact,
            severity=severity,
            module=module[:40],
            title=scrub_request_text(title.strip())[:200],
            description=scrub_request_text(description.strip())[:10_000],
            context=cleaned,
            reported_at=timezone.now(),
        )
        if screenshot:
            digest = hashlib.sha256(screenshot).hexdigest()[:16]
            extension = "png" if shot_type == "image/png" else "jpg"
            item.screenshot_key = f"support/{item.public_id}/screenshot-{digest}.{extension}"
            item.screenshot_type = shot_type
            item.screenshot_size = len(screenshot)
            put_bytes(item.screenshot_key, screenshot, shot_type)
            item.save(update_fields=["screenshot_key", "screenshot_type", "screenshot_size"])
        _log(
            "support.request.created",
            item,
            user,
            severity=severity,
            kind=kind,
            screenshot=bool(screenshot),
        )
    push(item)
    return item


def open_deletion_request(user: Any) -> SupportRequest | None:
    """The person's account-deletion request still being handled, if any."""
    return (
        SupportRequest.objects.filter(reporter=user, kind=Kind.ACCOUNT_DELETION)
        .exclude(status=Status.CLOSED)
        .order_by("-reported_at")
        .first()
    )


def request_account_deletion(
    user: Any,
    *,
    reason: str = "",
    context: Mapping[str, Any] | None = None,
    org_id: Any = None,
) -> tuple[SupportRequest, bool]:
    """Ask Numo9 to delete ``user``'s account (Y-02-T44; App Store 5.1.1(v), Google Play).

    One open request per person: asking again returns the open one (``created`` False) and sends
    no second email. A new request is a support ticket of kind ``account_deletion`` (audited, sent
    to GitHub like every ticket, without the person's name or email), then the person gets a
    confirmation email in their language with the request number. Support verifies and deletes
    the account (or explains what must be kept by law) — nothing is deleted automatically.
    """
    existing = open_deletion_request(user)
    if existing is not None:
        return existing, False
    organisation = resolve_org(user, org_id)
    given = {k: str(v)[:500] for k, v in (context or {}).items() if k in CONTEXT_KEYS and v}
    cleaned = scrub_context(given)
    cleaned["role"] = role_keys(user, organisation)
    with transaction.atomic():
        item = SupportRequest.objects.create(
            source=Source.IN_APP,
            reporter=user,
            organisation=organisation,
            kind=Kind.ACCOUNT_DELETION,
            severity=Severity.SEV_3,
            module="account",
            title="Account deletion request",
            description=scrub_request_text(reason.strip())[:10_000],
            context=cleaned,
            reported_at=timezone.now(),
        )
        _log("support.account_deletion.requested", item, user)
        transaction.on_commit(lambda: send_deletion_confirmation(item))
    push(item)
    return item, True


def send_deletion_confirmation(item: SupportRequest) -> None:
    """Email the person that their deletion request was received (their language)."""
    user = item.reporter
    if user is None or not user.email:
        return
    with translation.override(getattr(user, "locale", None) or "en-ca"):
        subject = _(
            "We received your request to delete your Numo9 account (request #%(number)s)"
        ) % {"number": item.pk}
        body = _(
            "Hello,\n\n"
            "We received your request to delete your Numo9 account (%(email)s) on %(date)s. "
            "Your request number is #%(number)s.\n\n"
            "Our support team will confirm it is really you, then delete your account and your "
            "personal information within 30 days. Records an organisation must keep by law "
            "(for example its accounting and payroll records) stay with that organisation.\n\n"
            "If you didn't ask for this, reply to this email or contact support at %(support)s "
            "right away."
        ) % {
            "email": user.email,
            "date": timezone.localdate(item.reported_at).isoformat(),
            "number": item.pk,
            "support": settings.NUMO9_SUPPORT_URL,
        }
    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email])


def issue_labels(item: SupportRequest) -> list[str]:
    names = [labels.SEVERITY[item.severity], labels.KIND[item.kind]]
    if item.source == Source.IN_APP:
        names.append(labels.SOURCE_IN_APP)
    if item.module:
        names.append(f"{labels.MODULE_PREFIX}{item.module}")
    return names


def issue_body(item: SupportRequest) -> str:
    context = item.context or {}
    organisation = item.organisation
    rows = [
        ("Numo9 request", f"#{item.pk} ({item.public_id})"),
        ("Reported at", item.reported_at.isoformat(timespec="seconds")),
        ("Reporter", str(item.reporter.public_id) if item.reporter else "—"),
        (
            "Organisation",
            f"{organisation.name} ({organisation.public_id})" if organisation else "—",
        ),
        ("Role", ", ".join(context.get("role") or []) or "—"),
        ("Impact (reporter)", item.get_impact_display() if item.impact else "—"),
        ("Proposed severity", item.severity),
        ("Route", context.get("route") or "—"),
        ("App version", context.get("app_version") or "—"),
        ("Last error ID", context.get("last_error_id") or "—"),
        ("Browser", context.get("user_agent") or "—"),
        ("Screenshot", "Yes — in Numo9 (Console › Support)" if item.screenshot_key else "No"),
    ]
    table = "\n".join(f"| {k} | {str(v).replace('|', '/')} |" for k, v in rows)
    return (
        f"{item.description or '_No description._'}\n\n"
        "### Context (captured automatically, PII scrubbed)\n\n"
        f"| | |\n|---|---|\n{table}\n\n"
        "_Created by Numo9 Report a problem. Severity is the reporter's proposal; confirm it at "
        "triage with the hypercare severity matrix._\n"
    )


def push(item: SupportRequest) -> bool:
    """Create the GitHub issue of ``item`` (once). False when it stays pending."""
    if item.github_number is not None:
        return True
    try:
        created = tracker().create_issue(
            f"[#{item.pk}] {item.title}", issue_body(item), issue_labels(item)
        )
    except TrackerError as error:
        item.sync_attempts += 1
        item.sync_error = str(error)[:300]
        item.sync_state = (
            SyncState.FAILED if item.sync_attempts >= MAX_ATTEMPTS else SyncState.PENDING
        )
        item.save(update_fields=["sync_attempts", "sync_error", "sync_state", "updated_at"])
        logger.warning("support: request %s not sent to GitHub: %s", item.pk, error)
        return False
    item.github_number, item.github_url = created.number, created.url
    item.sync_state, item.sync_error = SyncState.SYNCED, ""
    item.sync_attempts += 1
    item.save(
        update_fields=[
            "github_number",
            "github_url",
            "sync_state",
            "sync_error",
            "sync_attempts",
            "updated_at",
        ]
    )
    _log("support.request.issue_created", item, issue=created.number)
    return True


def push_pending() -> int:
    """Retry every pending request; the number now on GitHub."""
    sent = 0
    for item in SupportRequest.objects.filter(sync_state=SyncState.PENDING).order_by("pk"):
        sent += int(push(item))
    return sent
