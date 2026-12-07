"""Shared helpers for the public API tests (W-01)."""

from __future__ import annotations

from typing import Any

from numo9.accounts.models import User
from numo9.public_api.models import ApiKey
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember, OrganisationRole

ALL_SCOPES = [
    "accounting:read",
    "accounting:write",
    "tax:read",
    "payroll:read",
    "inventory:read",
    "inventory:write",
    "finance:read",
    "files:write",
    "webhooks:manage",
]


def org_and_owner(
    name: str = "Maple & Pine Supply Co.", email: str = "dana@maple.ca"
) -> tuple[Organisation, User]:
    organisation = Organisation.objects.create(name=name)
    user = User.objects.filter(email=email).first() or User.objects.create_user(
        email=email, name="Dana Lee"
    )
    OrganisationMember.objects.create(
        organisation=organisation, user=user, role=OrganisationRole.OWNER
    )
    return organisation, user


def issue_key(
    organisation: Organisation, scopes: list[str] | None = None, **fields: Any
) -> tuple[ApiKey, str]:
    with org_context(organisation):
        return ApiKey.issue(
            organisation,
            name=fields.pop("name", "Integration"),
            scopes=ALL_SCOPES if scopes is None else scopes,
            **fields,
        )


def bearer(plain: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {plain}"}
