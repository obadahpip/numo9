"""Policy library (M-05-T07): policies, versions, publication and acknowledgement requests.

- ``create_policy(organisation, title, user, description="", audience=…, departments=(),
  body="", document=None)`` — the policy with its draft version 1;
- ``draft_version(policy, user)`` — the policy's draft, or a new one (next number) starting from
  the current version's text and document;
- ``publish(version, user)`` — the draft becomes the current version (``published_at`` /
  ``published_by``); the previous published version is **retired** and its unanswered requests
  **superseded**; every employee the policy applies to on that day (``audience``) gets a pending
  ``Acknowledgement`` for the new version (M-04-T08) and a notification (A-07,
  ``hrdocs.policy_published`` — in the app and by email per their preferences, in their language:
  texts render in the reader's language). Earlier acknowledgements stay in the history. A
  publication with nothing to publish (no text and no document) is refused
  (``hrdocs.policy.empty``); only a draft can be published (``hrdocs.policy.not_draft``);
- ``audience(policy, day=None)`` — the employees it applies to: active or on leave, employees
  (not contractors), and for a department policy those whose primary assignment is in one of its
  departments that day (M-02);
- ``summary(policy, day=None)`` → ``AckSummary`` — of the current version: acknowledged / audience
  and the percent (employees who acknowledged the current version ÷ employees it applies to);
- ``outstanding(policy)`` — who hasn't acknowledged the current version yet (with their request);
  ``remind(policy, user)`` — one reminder each (A-07 ``hrdocs.policy_reminder``, category
  Reminders); someone hired after the publication is asked then; anyone reminded in the last
  12 hours is skipped (M-05-T09).

Workers reach notifications through their Numo9 user (``numo9.leave.routing.user_for_worker``, the
M-06 self-service link); a worker without a user still gets the pending request (HR can record a
paper copy).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from functools import partial
from typing import Any

from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

from .models import (
    Acknowledgement,
    AcknowledgementStatus,
    HrDocsError,
    Policy,
    PolicyAudience,
    PolicyVersion,
    PolicyVersionStatus,
)

DOCUMENT_TYPE = "hrdocs.PolicyVersion"
PUBLISHED = "hrdocs.policy_published"

register_event(
    PUBLISHED, NotificationCategory.DOCUMENTS, title_key="notifications.hrdocs.policy_published"
)
register_text(
    "notifications.hrdocs.policy_published",
    _("Please read and acknowledge: %(policy)s"),
    _("%(organisation)s published version %(version)s of %(policy)s. Read it and acknowledge it."),
)


def _user(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


@transaction.atomic
def create_policy(
    organisation: Any,
    title: str,
    user: Any = None,
    *,
    description: str = "",
    audience: str = PolicyAudience.ALL_EMPLOYEES,
    departments: Any = (),
    body: str = "",
    document: Any = None,
) -> Policy:
    policy = Policy(
        organisation=organisation, title=title, description=description, audience=audience
    )
    policy.created_by = _user(user)
    policy.save()
    if departments:
        policy.departments.set(departments)
    check_audience(policy)
    version = PolicyVersion(
        organisation=organisation, policy=policy, version=1, body=body, document=document
    )
    version.created_by = _user(user)
    version.save()
    return policy


def check_audience(policy: Policy) -> None:
    if policy.audience == PolicyAudience.DEPARTMENTS and not policy.departments.exists():
        raise HrDocsError.on(
            "departments",
            _("Choose at least one department, or apply the policy to all employees."),
            "hrdocs.policy.departments",
        )


@transaction.atomic
def draft_version(policy: Policy, user: Any = None) -> PolicyVersion:
    existing = policy.draft
    if existing is not None:
        return existing
    latest = policy.versions.filter(deleted_at__isnull=True).order_by("-version").first()
    current = policy.current_version
    version = PolicyVersion(
        organisation_id=policy.organisation_id,
        policy=policy,
        version=(latest.version + 1) if latest is not None else 1,
        body=current.body if current is not None else "",
        document=current.document if current is not None else None,
    )
    version.created_by = _user(user)
    version.save()
    return version


def audience(policy: Policy, day: dt.date | None = None) -> models.QuerySet[Any]:
    from numo9.people.models import Worker, WorkerStatus, WorkerType

    day = day or timezone.localdate()
    workers = Worker.objects.filter(
        organisation_id=policy.organisation_id,
        deleted_at__isnull=True,
        type=WorkerType.EMPLOYEE,
        status__in=(WorkerStatus.ACTIVE, WorkerStatus.ON_LEAVE),
    )
    if policy.audience == PolicyAudience.DEPARTMENTS:
        from numo9.people.tracking import department_of

        wanted = set(policy.departments.values_list("pk", flat=True))
        ids = [
            w.pk
            for w in workers
            if (found := department_of(w, day)) is not None and found.pk in wanted
        ]
        workers = workers.filter(pk__in=ids)
    return workers.order_by("legal_last_name", "legal_first_name", "pk")


@transaction.atomic
def publish(version: PolicyVersion, user: Any, *, day: dt.date | None = None) -> PolicyVersion:
    from . import acknowledgements

    version = PolicyVersion.objects.select_for_update().get(pk=version.pk)
    policy = Policy.objects.select_for_update().get(pk=version.policy_id)
    if version.status != PolicyVersionStatus.DRAFT:
        raise HrDocsError.on(
            "status", _("Only a draft version can be published."), "hrdocs.policy.not_draft"
        )
    if not version.body and version.document_id is None:
        raise HrDocsError.on(
            "body",
            _("Add the policy text or attach its document before publishing."),
            "hrdocs.policy.empty",
        )
    if not getattr(user, "is_authenticated", False):
        raise HrDocsError.on("published_by", _("Sign in to publish."), "hrdocs.policy.user")
    check_audience(policy)
    now = timezone.now()
    previous = list(
        policy.versions.filter(status=PolicyVersionStatus.PUBLISHED, deleted_at__isnull=True)
    )
    for old in previous:
        old.status = PolicyVersionStatus.RETIRED
        old.save()
    Acknowledgement.objects.filter(
        document_type=DOCUMENT_TYPE,
        document_id__in=[p.public_id for p in policy.versions.exclude(pk=version.pk)],
        status=AcknowledgementStatus.PENDING,
        deleted_at__isnull=True,
    ).update(status=AcknowledgementStatus.SUPERSEDED, updated_at=now)
    version.status = PolicyVersionStatus.PUBLISHED
    version.published_at = now
    version.published_by = user
    version.save()
    workers = list(audience(policy, day))
    for worker in workers:
        acknowledgements.request(worker, version, user)
    transaction.on_commit(partial(_notify, version.pk, [w.pk for w in workers]))
    return version


def _notify(version_id: int, worker_ids: list[int], event: str = PUBLISHED) -> None:
    from numo9.leave.routing import user_for_worker
    from numo9.notifications.services import notify
    from numo9.people.models import Worker

    version = PolicyVersion._base_manager.select_related("policy", "organisation").get(
        pk=version_id
    )
    workers = Worker._base_manager.filter(pk__in=worker_ids)
    recipients = [u for u in (user_for_worker(w) for w in workers) if u is not None]
    if recipients:
        notify(
            event,
            recipients,
            organisation=version.organisation,
            params=params(version),
            link=link(version),
        )


def params(version: PolicyVersion) -> dict[str, Any]:
    return {
        "policy": version.policy.title,
        "version": version.version,
        "organisation": str(version.organisation),
    }


def link(version: PolicyVersion) -> str:
    """The policy in the library (M-05-T09). Seam: self-service (M-06) points employees to its
    own page to read and acknowledge."""
    return f"/o/{version.organisation.public_id}/people/policies?policy={version.policy.public_id}"


@dataclass(frozen=True)
class AckSummary:
    version: PolicyVersion | None
    acknowledged: int
    audience: int

    @property
    def percent(self) -> int:
        """Whole percent, rounded half up (never 100 unless everyone acknowledged)."""
        if not self.audience:
            return 0
        if self.acknowledged >= self.audience:
            return 100
        value = (Decimal(self.acknowledged) * 100 / Decimal(self.audience)).quantize(
            Decimal(1), rounding=ROUND_HALF_UP
        )
        return min(int(value), 99)

    @property
    def outstanding(self) -> int:
        return max(self.audience - self.acknowledged, 0)


def summary(policy: Policy, day: dt.date | None = None) -> AckSummary:
    current = policy.current_version
    people = audience(policy, day)
    if current is None:
        return AckSummary(None, 0, people.count())
    done = Acknowledgement.objects.filter(
        document_type=DOCUMENT_TYPE,
        document_id=current.public_id,
        status=AcknowledgementStatus.ACKNOWLEDGED,
        deleted_at__isnull=True,
        worker__in=people,
    ).count()
    return AckSummary(current, done, people.count())


# ---- reminders and the library's lists (M-05-T09) ------------------------------------------------

REMINDER = "hrdocs.policy_reminder"
#: A worker reminded less than this long ago is skipped (a double click sends nothing twice).
REMIND_GAP = dt.timedelta(hours=12)

register_event(
    REMINDER, NotificationCategory.REMINDERS, title_key="notifications.hrdocs.policy_reminder"
)
register_text(
    "notifications.hrdocs.policy_reminder",
    _("Reminder: please acknowledge %(policy)s"),
    _("Version %(version)s of %(policy)s is waiting for your acknowledgement."),
)


def outstanding(
    policy: Policy, day: dt.date | None = None
) -> list[tuple[Any, Acknowledgement | None]]:
    """Employees the policy applies to who haven't acknowledged its current version, with their
    request (``None`` for someone who joined after the publication)."""
    current = policy.current_version
    if current is None:
        return []
    rows = {
        a.worker_id: a
        for a in Acknowledgement.objects.filter(
            document_type=DOCUMENT_TYPE, document_id=current.public_id, deleted_at__isnull=True
        )
    }
    return [
        (worker, rows.get(worker.pk))
        for worker in audience(policy, day)
        if rows.get(worker.pk) is None
        or rows[worker.pk].status != AcknowledgementStatus.ACKNOWLEDGED
    ]


@transaction.atomic
def remind(policy: Policy, user: Any, *, day: dt.date | None = None) -> int:
    """Remind everyone who hasn't acknowledged the current version (one notification each, A-07,
    in their language); someone without a request yet (hired after the publication) is asked
    now. Workers reminded in the last 12 hours are skipped. Returns how many were reminded."""
    from . import acknowledgements

    current = policy.current_version
    if current is None:
        raise HrDocsError.on(
            "policy", _("Publish the policy before sending reminders."), "hrdocs.policy.unpublished"
        )
    if not getattr(user, "is_authenticated", False):
        raise HrDocsError.on("user", _("Sign in to send reminders."), "hrdocs.policy.user")
    now = timezone.now()
    reminded: list[int] = []
    for worker, row in outstanding(policy, day):
        if row is None:
            row = acknowledgements.request(worker, current, user)
        if row.last_reminded_at is not None and now - row.last_reminded_at < REMIND_GAP:
            continue
        row.reminder_count += 1
        row.last_reminded_at = now
        row.save()
        reminded.append(worker.pk)
    if reminded:
        transaction.on_commit(partial(_notify, current.pk, reminded, REMINDER))
    return len(reminded)
