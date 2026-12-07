"""Accent-insensitive search and French (Canada) collation (X-01-T20, ADR-0021).

Acceptance: searching ``elise`` finds ``Élise`` (contact list and global search, A-09); sorting
places ``École`` with the E's; the sort is served by an index (EXPLAIN).
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.db import connection
from django.test import Client

from numo9.accounts.models import User
from numo9.contacts.models import Contact
from numo9.i18n.collation import COLLATION, collated, unaccented_icontains
from numo9.search.api import ranked_documents
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.contact_helpers import contact

pytestmark = pytest.mark.django_db

NAMES = [
    "Zénith Plomberie",
    "École Saint-Jean",
    "Elise Martin",
    "Émile Roy",
    "Élise Tremblay",
    "Ébénisterie Gagnon",
    "eagle Supply",
    "Alpha Ltée",
]


@pytest.fixture
def org() -> Organisation:
    organisation = Organisation.objects.create(name="Boulangerie Laval inc.")
    with org_context(organisation):
        for name in NAMES:
            contact(organisation, name)
    return organisation


def browser(org: Organisation) -> Client:
    user = User.objects.create_user(
        f"o-{uuid.uuid4().hex[:8]}@laval.ca", password="x" * 12, name="O"
    )
    OrganisationMember.objects.create(organisation=org, user=user, role="owner")
    client = Client()
    client.force_login(user)
    return client


def listed(org: Organisation, **params: Any) -> list[str]:
    response = browser(org).get(f"/api/v1/o/{org.public_id}/contacts", params)
    assert response.status_code == 200, response.content
    return [row["display_name"] for row in response.json()["results"]]


def test_contact_list_sorts_in_french_collation(org: Organisation) -> None:
    assert listed(org) == [
        "Alpha Ltée",
        "eagle Supply",
        "Ébénisterie Gagnon",
        "École Saint-Jean",
        "Elise Martin",
        "Élise Tremblay",
        "Émile Roy",
        "Zénith Plomberie",
    ]  # École with the E's (not after Z, as a byte order would put it)


def test_contact_search_ignores_accents_and_case(org: Organisation) -> None:
    assert listed(org, q="elise") == ["Elise Martin", "Élise Tremblay"]
    assert listed(org, q="ÉLISE") == ["Elise Martin", "Élise Tremblay"]
    assert listed(org, q="ecole") == ["École Saint-Jean"]
    assert listed(org, q="ltee") == ["Alpha Ltée"]


def test_global_search_finds_accented_names(org: Organisation) -> None:
    with org_context(org):
        titles = [document.title for _tier, _score, document in ranked_documents("elise")]
    assert "Élise Tremblay" in titles and "Elise Martin" in titles


def test_helpers_on_a_queryset(org: Organisation) -> None:
    with org_context(org):
        rows = Contact.objects.all()
        found = unaccented_icontains(rows, ("display_name",), "EMILE").values_list(
            "display_name", flat=True
        )
        assert list(found) == ["Émile Roy"]
        ordered = list(
            rows.order_by(collated("display_name")).values_list("display_name", flat=True)
        )
    assert (
        ordered.index("École Saint-Jean")
        < ordered.index("Elise Martin")
        < ordered.index("Zénith Plomberie")
    )


def test_sort_is_served_by_the_collation_index(org: Organisation) -> None:
    table = Contact._meta.db_table
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1 FROM pg_collation WHERE collname = %s", [COLLATION])
        assert cursor.fetchone() is not None
        cursor.execute("SET LOCAL enable_seqscan = off")
        cursor.execute(
            f"EXPLAIN SELECT id FROM {table} WHERE organisation_id = %s "  # noqa: S608
            f'ORDER BY display_name COLLATE "{COLLATION}" LIMIT 50',
            [org.pk],
        )
        plan = "\n".join(row[0] for row in cursor.fetchall())
    assert "contacts_contact_name_icu_idx" in plan, plan
