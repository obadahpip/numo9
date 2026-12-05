"""M-01-T17 — workers in the global search: name and employee number, never the SIN.

Acceptance: searching "Chen" returns the worker; searching the SIN's digits returns nothing.
Also: exact employee number and External ID first, preferred name, subtitle (type · province ·
status), no SIN or last digits in the stored document, an archived worker leaves the index,
role filtering (HR / Payroll see workers, Sales and Employee don't), the record opens the profile.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.search.models import SearchDocument
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.people_helpers import SIN_A, worker

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def as_role(org: Organisation, role: str) -> Client:
    person = User.objects.create_user(f"{role}@mapleandpine.ca", name=role)
    OrganisationMember.objects.create(organisation=org, user=person, role=role)
    client = Client()
    client.force_login(person)
    return client


def workers(client: Client, org: Organisation, q: str) -> list[dict[str, Any]]:
    response = client.get(f"/api/v1/o/{org.public_id}/search", {"q": q})
    assert response.status_code == 200, response.content
    return [r for r in response.json()["records"] if r["type"] == "people.worker"]


def test_name_and_number_found_sin_never(org: Organisation) -> None:
    maya = worker(org, sin=SIN_A, status="active", external_id="ADP-001")
    worker(
        org,
        legal_first_name="Grace",
        legal_last_name="Okafor",
        preferred_name="Gigi",
        province_of_employment="BC",
    )
    owner = as_role(org, "owner")
    [found] = workers(owner, org, "Chen")
    assert found["title"] == "Maya Chen" and found["subtitle"] == "Employee · ON · Active"
    assert found["url"] == f"/o/{org.public_id}/people/employees/{maya.public_id}"
    assert workers(owner, org, "E-0001")[0]["title"] == "Maya Chen"
    assert workers(owner, org, "ADP-001")[0]["title"] == "Maya Chen"
    assert workers(owner, org, "Gigi")[0]["title"] == "Gigi Okafor"
    for digits in (SIN_A, "046 454 286", "046454", "286"):
        assert workers(owner, org, digits) == [], digits
    with org_context(org):
        stored = json.dumps(
            list(SearchDocument.objects.filter(object_type="people.worker").values()), default=str
        )
    assert SIN_A not in stored and "286" not in stored


def test_archived_worker_leaves_the_index(org: Organisation) -> None:
    maya = worker(org)
    with org_context(org):
        maya.soft_delete()
    assert workers(as_role(org, "owner"), org, "Chen") == []


def test_results_follow_roles(org: Organisation) -> None:
    worker(org)
    assert workers(as_role(org, "hr"), org, "Chen")
    assert workers(as_role(org, "payroll"), org, "Chen")
    assert workers(as_role(org, "sales"), org, "Chen") == []
    assert workers(as_role(org, "employee"), org, "Chen") == []
