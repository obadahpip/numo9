"""Shared helpers for the timesheets tests (J-02)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.accounts.models import User
from numo9.projects.models import Project
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.timesheets.models import TimeEntry
from tests.project_helpers import project

MONDAY = dt.date(2026, 11, 23)


def member(organisation: Organisation, email: str, name: str, role: str = "employee") -> User:
    person = User.objects.create_user(email, name=name)
    OrganisationMember.objects.create(organisation=organisation, user=person, role=role)
    return person


def books(name: str = "Maple & Pine Supply Co.") -> dict[str, Any]:
    """An organisation with its owner (Dana), two employees (Alex, Jo) and a project."""
    org = Organisation.objects.create(name=name)
    return {
        "org": org,
        "owner": member(org, "dana@maple.ca", "Dana Lee", "owner"),
        "alex": member(org, "alex@maple.ca", "Alex Morin"),
        "jo": member(org, "jo@maple.ca", "Jo Tremblay"),
        "reno": project(org, "RENO-24", "Kitchen renovation"),
    }


def entry(
    person: User,
    target: Project,
    day: dt.date = MONDAY,
    minutes: int | None = 60,
    **fields: Any,
) -> TimeEntry:
    """Create and save an entry directly (every model rule runs)."""
    with org_context(target.organisation):
        made = TimeEntry(
            organisation=target.organisation,
            user=person,
            project=target,
            date=day,
            minutes=minutes,
            **fields,
        )
        made.save()
        return made
