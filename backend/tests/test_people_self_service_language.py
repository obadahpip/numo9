"""M-06-T12 — employee language default: accepting a self-service invitation gives a person who
hasn't chosen a language the employee's (worker EN / FR — the language of their stubs, slips and
letters), so API messages and notifications reach them in it; a person who already chose French
keeps it; the self-service root reports the worker's language for the web app's default."""

from __future__ import annotations

import pytest

from numo9.accounts.models import User
from numo9.people import worker_users
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db


def test_french_employee_reads_self_service_in_french() -> None:
    org = Organisation.objects.create(name="Érablière Tremblay inc.")
    hr = User.objects.create_user("rh@erabliere.ca", password="x" * 12, name="RH")
    OrganisationMember.objects.create(organisation=org, user=hr, role="hr")
    luc = worker(
        org,
        legal_first_name="Luc",
        legal_last_name="Tremblay",
        email="luc@erabliere.ca",
        language="fr-ca",
        province_of_employment="QC",
        province="QC",
        postal_code="",
    )
    with org_context(org):
        _row, issued = worker_users.invite(luc, by=hr)
    user = User.objects.create_user("luc@erabliere.ca", password="x" * 12, name="Luc Tremblay")
    assert user.locale == "en-ca"  # the default
    from numo9.tenancy import invitations

    invitations.accept(issued.token, user)
    user.refresh_from_db()
    assert user.locale == "fr-ca"
    from django.test import Client

    c = Client()
    c.force_login(user)
    body = c.get(f"/api/v1/o/{org.public_id}/me").json()
    assert body["worker"]["language"] == "fr-ca"
    refused = c.get(f"/api/v1/o/{org.public_id}/me/pay-stubs/7d5f8c5e-0000-4000-8000-000000000000")
    assert refused.json()["detail"].startswith("Aucun de vos propres dossiers")  # French message


def test_a_chosen_language_is_kept() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    maya = worker(org, language="en-ca")
    user = User.objects.create_user("maya@x.ca", password="x" * 12, name="Maya", locale="fr-ca")
    worker_users.language_default(user, maya)
    user.refresh_from_db()
    assert user.locale == "fr-ca"  # chose French: an English worker record doesn't change it
