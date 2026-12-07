"""The production smoke organisation (T-05-T19).

``ensure_smoke_organisation(email, password)`` creates — or finds and repairs — the dedicated
organisation the production smoke suite (``frontend/smoke/``) signs in to: "Numo9 Smoke Test"
with the Canadian chart for Ontario and one customer, and the smoke user as its **admin** (not an
owner: it can't touch billing; not platform staff). The suite's sandbox actions (create and
archive a contact) only ever touch this organisation. Idempotent: run it after every production
deploy that resets data, and to rotate the smoke user's password.

Refused for a user who holds a platform role or belongs to another organisation — the smoke user
must never see real data.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.db import transaction

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    OrganisationStatus,
    PracticeMember,
)

NAME = "Numo9 Smoke Test"


class SmokeSetupRefused(RuntimeError):
    """The smoke user can't be used safely (named in the message)."""


@dataclass
class SmokeOrganisation:
    organisation: Organisation
    user: User
    created: bool


@transaction.atomic
def ensure_smoke_organisation(email: str, password: str | None) -> SmokeOrganisation:
    from numo9.contacts.models import Contact
    from numo9.ledger.models import Account
    from numo9.ledger.template import load_template
    from numo9.rbac.resolver import platform_permissions

    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        if not password:
            raise SmokeSetupRefused("A new smoke user needs a password (SMOKE_PASSWORD).")
        user = User.objects.create_user(email=email, password=password, name="Smoke test")
    elif password:
        user.set_password(password)
        user.save(update_fields=["password"])
    if platform_permissions(user):
        raise SmokeSetupRefused(f"{email} is platform staff: use a dedicated smoke user.")
    if PracticeMember.objects.filter(user=user).exists():
        raise SmokeSetupRefused(f"{email} belongs to a practice: use a dedicated smoke user.")
    others = OrganisationMember.objects.filter(user=user).exclude(organisation__name=NAME)
    if others.exists():
        raise SmokeSetupRefused(f"{email} belongs to other organisations: use a dedicated user.")
    membership = (
        OrganisationMember.objects.filter(user=user, organisation__name=NAME)
        .select_related("organisation")
        .first()
    )
    created = membership is None
    if membership is None:
        organisation = Organisation.objects.create(
            name=NAME, status=OrganisationStatus.ACTIVE, time_zone="America/Toronto"
        )
        OrganisationMember.objects.create(organisation=organisation, user=user, role="admin")
    else:
        organisation = membership.organisation
        if membership.role != "admin":
            membership.role = "admin"
            membership.save(update_fields=["role"])
    with org_context(organisation):
        if not Account.objects.exists():
            load_template(organisation, "ON")
        if not Contact.objects.filter(display_name="Smoke Customer Ltd.").exists():
            Contact(
                organisation=organisation, display_name="Smoke Customer Ltd.", roles=["customer"]
            ).save()
    return SmokeOrganisation(organisation, user, created)
