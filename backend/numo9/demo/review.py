"""App Review demo account (Y-04-T09): a demo organisation for the store reviewers.

``seed_review_account(owner, employee)`` creates the review organisation the first time and
**refreshes** it on every later run (``manage.py seed_review_account``, wrapped by
``mobile/scripts/seed-review-account``):

- the organisation is a U-07 demo (``create_demo`` from the template of the current seed
  version; on later runs ``reset_demo`` returns it to the seed — same organisation, same public
  id, fresh data, the seed version moved forward when it changed);
- **owner** — the reviewer who sees the owner experience (Home, Sales, Capture, Approvals, More);
- **employee** — the reviewer who sees the employee experience (Home, Pay, Requests, Time): an
  ``employee`` member linked to an active worker of the organisation (M-06 self-service);
- both accounts: the password from the secret store (never in the repository), verified email,
  no two-factor authentication (authenticators and recovery codes removed — App Review has no
  way to receive a code), sign-in lockout cleared, English profile.

The organisation is found again through the owner's membership (the demo where the review owner
is ``owner``). Real accounts are never touched: an address that belongs to anyone with another
organisation, a practice membership or a platform role is refused (``ReviewAccountError``).

The demo inactivity purge (U-07-T09) applies to this demo as to any other: run the refresh before
every submission (docs/mobile/store-checklist.md A1, G8) — it records activity, so the demo stays
for 30 days after each run.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

from allauth.account.models import EmailAddress
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    OrganisationRole,
    OrganisationStatus,
    PracticeMember,
)

from .cloning import create_demo, pristine_hash
from .reset import reset_demo

#: The organisation's name (shown in the app's organisation switcher and on every screen).
REVIEW_ORG_NAME = "Maple & Pine Renovations (App Review demo)"
OWNER_NAME = "Alex Reviewer"
EMPLOYEE_FIRST, EMPLOYEE_LAST = "Jordan", "Reviewer"


class ReviewAccountError(RuntimeError):
    """The review accounts can't be set up safely (address of a real account, weak password…)."""


@dataclass(frozen=True)
class ReviewCredentials:
    email: str
    password: str


@dataclass(frozen=True)
class ReviewAccount:
    organisation: Organisation
    owner: User
    employee: User
    created: bool
    pristine_hash: str


def _refuse_real_account(user: User, allowed: Organisation | None) -> None:
    """Refuse an address that is someone's real account: other organisations, practices, roles."""
    from numo9.rbac.models import RoleAssignment

    others = OrganisationMember.objects.filter(user=user)
    if allowed is not None:
        others = others.exclude(organisation=allowed)
    if others.exists():
        raise ReviewAccountError(
            f"{user.email} belongs to another organisation: use a dedicated review address."
        )
    if PracticeMember.objects.filter(user=user).exists():
        raise ReviewAccountError(f"{user.email} is a practice member: use a review address.")
    if RoleAssignment.objects.filter(user=user).exists():
        raise ReviewAccountError(f"{user.email} has a platform role: use a review address.")


def _account(credentials: ReviewCredentials, name: str, organisation: Organisation | None) -> User:
    """Create or refresh one reviewer: password, verified email, no 2FA, lockout cleared."""
    from allauth.mfa.models import Authenticator

    from numo9.security import bruteforce

    _precheck(credentials, organisation)
    email = credentials.email.strip().lower()
    user = User.objects.filter(email=email).first() or User(email=email, name=name)
    user.name = name
    user.is_active = True
    user.locale = "en-CA"
    user.set_password(credentials.password)
    user.save()
    EmailAddress.objects.filter(user=user).exclude(email__iexact=email).delete()
    EmailAddress.objects.update_or_create(
        user=user, email=email, defaults={"verified": True, "primary": True}
    )
    Authenticator.objects.filter(user=user).delete()
    bruteforce.clear(email)
    return user


def _precheck(credentials: ReviewCredentials, organisation: Organisation | None) -> None:
    email = credentials.email.strip().lower()
    user = User.objects.filter(email=email).first()
    if user is not None:
        _refuse_real_account(user, organisation)
    try:
        validate_password(credentials.password, user or User(email=email))
    except ValidationError as exc:
        raise ReviewAccountError(f"{email}: {' '.join(exc.messages)}") from exc


def find_review_organisation(owner_email: str) -> Organisation | None:
    """The demo where the review owner is ``owner`` (oldest first), or None."""
    return (
        Organisation.objects.filter(
            is_demo=True,
            status=OrganisationStatus.DEMO,
            members__user__email=owner_email.strip().lower(),
            members__role=OrganisationRole.OWNER,
        )
        .order_by("created_at", "pk")
        .first()
    )


def _member(organisation: Organisation, user: User, role: str) -> None:
    OrganisationMember.objects.update_or_create(
        organisation=organisation, user=user, defaults={"role": role}
    )


def _employee_worker(organisation: Organisation, user: User) -> None:
    """An active worker linked to the employee reviewer (kept across refreshes)."""
    from numo9.people.lifecycle import activate
    from numo9.people.models import Worker, WorkerStatus
    from numo9.people.worker_users import link, link_of

    with org_context(organisation):
        if link_of(user, organisation) is not None:
            return
        worker = Worker.objects.filter(email=user.email, deleted_at__isnull=True).first()
        if worker is None:
            worker = Worker(
                organisation=organisation,
                legal_first_name=EMPLOYEE_FIRST,
                legal_last_name=EMPLOYEE_LAST,
                email=user.email,
                province_of_employment="ON",
                hire_date=timezone.localdate() - dt.timedelta(days=365),
            )
            worker.full_clean()
            worker.save()
        if worker.status == WorkerStatus.DRAFT:
            activate(worker)
        link(worker, user)


def seed_review_account(owner: ReviewCredentials, employee: ReviewCredentials) -> ReviewAccount:
    """Create or refresh the App Review demo organisation and its two reviewers (idempotent)."""
    if owner.email.strip().lower() == employee.email.strip().lower():
        raise ReviewAccountError("The owner and the employee reviewer need two different addresses")
    organisation = find_review_organisation(owner.email)
    created = organisation is None
    # Refuse before anything is built: real accounts, weak passwords.
    for credentials in (owner, employee):
        _precheck(credentials, organisation)
    if organisation is None:
        organisation = create_demo(name=REVIEW_ORG_NAME)
    else:
        # Same organisation, data back to the (current) seed; members and workers are kept.
        reset_demo(organisation)
        organisation.refresh_from_db()
    with transaction.atomic():
        owner_user = _account(owner, OWNER_NAME, organisation)
        employee_user = _account(employee, f"{EMPLOYEE_FIRST} {EMPLOYEE_LAST}", organisation)
        _member(organisation, owner_user, OrganisationRole.OWNER)
        _member(organisation, employee_user, OrganisationRole.EMPLOYEE)
        _employee_worker(organisation, employee_user)
        Organisation.objects.filter(pk=organisation.pk).update(
            name=REVIEW_ORG_NAME, last_active_at=timezone.now()
        )
    organisation.refresh_from_db()
    return ReviewAccount(
        organisation=organisation,
        owner=owner_user,
        employee=employee_user,
        created=created,
        pristine_hash=pristine_hash(organisation),
    )
