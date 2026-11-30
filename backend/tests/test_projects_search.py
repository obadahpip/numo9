"""J-01-T11 — projects in the global search (A-09).

Acceptance: searching a project's code finds it first (an exact code match) and its result opens
the project page; a prefix of the code, a word of the name and the customer find it too; a
renamed project is re-indexed; another organisation's project is never found; someone without
the projects permission doesn't see it.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.project_helpers import customer, project

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    project(org, "RENO-24", "Kitchen renovation", contact=customer(org, "Birchwood Homes"))
    project(org, "RENO-25", "Bathroom refresh")
    project(org, "FIT-07", "Store fit-out")
    return org


def as_role(org: Organisation, role: str) -> Client:
    person = User.objects.create_user(f"{role}@maple.ca", name=role)
    OrganisationMember.objects.create(organisation=org, user=person, role=role)
    client = Client()
    client.force_login(person)
    return client


def records(client: Client, org: Organisation, q: str) -> list[dict[str, Any]]:
    response = client.get(f"/api/v1/o/{org.public_id}/search", {"q": q})
    assert response.status_code == 200, response.content
    return list(response.json()["records"])


def test_searching_the_code_opens_the_project(org: Organisation) -> None:
    owner = as_role(org, "owner")
    first = records(owner, org, "RENO-24")[0]
    assert (first["type"], first["title"], first["code"], first["match"]) == (
        "projects.project",
        "Kitchen renovation",
        "RENO-24",
        "code",
    )
    with org_context(org):
        from numo9.projects.models import Project

        reno = Project.objects.get(code="RENO-24")
    assert first["url"] == f"/o/{org.public_id}/projects/{reno.public_id}"
    assert "Birchwood Homes" in first["subtitle"] and "Active" in first["subtitle"]
    assert {r["code"] for r in records(owner, org, "reno")[:2]} == {"RENO-24", "RENO-25"}
    assert records(owner, org, "kitchen")[0]["code"] == "RENO-24"
    assert any(r["code"] == "RENO-24" for r in records(owner, org, "birchwood"))


def test_a_rename_reindexes_and_other_organisations_are_not_found(org: Organisation) -> None:
    owner = as_role(org, "owner")
    with org_context(org):
        from numo9.projects.models import Project

        fit = Project.objects.get(code="FIT-07")
        fit.name = "Café fit-out"
        fit.save()
    assert records(owner, org, "cafe")[0]["code"] == "FIT-07"
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    project(other, "NL-1", "Their project")
    assert records(owner, org, "NL-1") == []


def test_people_without_the_projects_permission_dont_see_them(org: Organisation) -> None:
    sales = as_role(org, "sales")
    assert all(r["type"] != "projects.project" for r in records(sales, org, "RENO-24"))
