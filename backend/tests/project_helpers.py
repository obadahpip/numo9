"""Shared helpers for the projects tests (J-01)."""

from __future__ import annotations

from typing import Any

from numo9.contacts.models import Contact
from numo9.projects.models import Project, ProjectTask
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def customer(organisation: Organisation, name: str = "Birchwood Homes", **fields: Any) -> Contact:
    with org_context(organisation):
        contact = Contact(
            organisation=organisation, display_name=name, roles=["customer"], **fields
        )
        contact.save()
        return contact


def project(
    organisation: Organisation,
    code: str = "RENO-24",
    name: str = "Kitchen renovation",
    **fields: Any,
) -> Project:
    """Create and save a project (runs every save rule)."""
    with org_context(organisation):
        made = Project(organisation=organisation, code=code, name=name, **fields)
        made.save()
        return made


def task(target: Project, name: str, **fields: Any) -> ProjectTask:
    with org_context(target.organisation):
        made = ProjectTask(organisation=target.organisation, project=target, name=name, **fields)
        made.save()
        return made
