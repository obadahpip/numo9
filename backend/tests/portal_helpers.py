"""Fixtures of the client portal tests (O-05): Maple & Pine Supply Co. (owner Ana Ruiz, a sales
member), served by Lakeview CPA (accountant Sam Patel, assigned), and Birch Dental — a second
organisation with its own owner, for the isolation tests."""

from __future__ import annotations

from typing import Any

from django.test import Client

from numo9.accounts.models import User
from numo9.ledger.template import load_template
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    Practice,
    PracticeAssignment,
    PracticeMember,
)


def browser(person: Any) -> Client:
    client = Client()
    client.force_login(person)
    return client


def person(email: str, name: str) -> User:
    return User.objects.create_user(email, name=name)


def portal_world(*, chart: bool = False) -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    other = Organisation.objects.create(name="Birch Dental")
    if chart:
        load_template(org, "ON")
        load_template(other, "ON")
    owner = person(f"ana-{org.pk}@maple.ca", "Ana Ruiz")
    sales = person(f"lee-{org.pk}@maple.ca", "Lee Wong")
    other_owner = person(f"bo-{other.pk}@birch.ca", "Bo Birch")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    OrganisationMember.objects.create(organisation=org, user=sales, role="sales")
    OrganisationMember.objects.create(organisation=other, user=other_owner, role="owner")
    practice = Practice.objects.create(name="Lakeview CPA")
    accountant = person(f"sam-{org.pk}@lakeview.ca", "Sam Patel")
    member = PracticeMember.objects.create(practice=practice, user=accountant, role="accountant")
    assignment = PracticeAssignment.objects.create(practice=practice, organisation=org)
    assignment.assigned_staff.add(member)
    return {
        "org": org,
        "other": other,
        "owner": owner,
        "sales": sales,
        "other_owner": other_owner,
        "practice": practice,
        "accountant": accountant,
    }
