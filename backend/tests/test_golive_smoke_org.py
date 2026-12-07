"""T-05-T19 — the smoke organisation the production smoke suite signs in to."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from numo9.contacts.models import Contact
from numo9.golive.smoke import NAME, SmokeSetupRefused, ensure_smoke_organisation
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.test_platform_lists import staff
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db


def test_creates_once_and_repairs(monkeypatch: pytest.MonkeyPatch) -> None:
    first = ensure_smoke_organisation("smoke@numo9.test", "S3cure-smoke-pass!")
    assert first.created and first.organisation.name == NAME and not first.organisation.is_demo
    assert first.user.check_password("S3cure-smoke-pass!")
    member = OrganisationMember.objects.get(organisation=first.organisation, user=first.user)
    assert member.role == "admin"
    with org_context(first.organisation):
        assert Account.objects.filter(system_role="ar").exists()
        assert Contact.objects.filter(display_name="Smoke Customer Ltd.").count() == 1
    member.role = "owner"
    member.save()
    again = ensure_smoke_organisation("smoke@numo9.test", "Rotated-pass-2!")
    assert not again.created and again.organisation == first.organisation
    assert OrganisationMember.objects.get(pk=member.pk).role == "admin"
    assert again.user.check_password("Rotated-pass-2!")
    assert Organisation.objects.filter(name=NAME).count() == 1
    with org_context(first.organisation):
        assert Contact.objects.filter(display_name="Smoke Customer Ltd.").count() == 1


def test_refuses_users_that_could_see_real_data() -> None:
    with pytest.raises(SmokeSetupRefused, match="needs a password"):
        ensure_smoke_organisation("new@numo9.test", None)
    staff("platform_support")
    with pytest.raises(SmokeSetupRefused, match="platform staff"):
        ensure_smoke_organisation("platform_support@numo9.ca", None)
    dana = user("dana@maple.ca")
    OrganisationMember.objects.create(
        organisation=Organisation.objects.create(name="Maple"), user=dana, role="owner"
    )
    with pytest.raises(SmokeSetupRefused, match="other organisations"):
        ensure_smoke_organisation("dana@maple.ca", None)


def test_command_prints_the_org_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SMOKE_PASSWORD", "S3cure-smoke-pass!")
    out = StringIO()
    call_command("seed_smoke_org", "--email", "smoke@numo9.test", stdout=out)
    org = Organisation.objects.get(name=NAME)
    assert f"SMOKE_ORG={org.public_id}" in out.getvalue()
    monkeypatch.delenv("SMOKE_PASSWORD")
    with pytest.raises(CommandError, match="needs a password"):
        call_command("seed_smoke_org", "--email", "other@numo9.test")


def test_the_smoke_suites_sandbox_action_works_for_the_smoke_user() -> None:
    """The calls smoke/production.smoke.spec.ts makes: create a contact, archive it."""
    from django.test import Client

    smoke = ensure_smoke_organisation("smoke@numo9.test", "S3cure-smoke-pass!")
    browser = Client()
    browser.force_login(smoke.user)
    base = f"/api/v1/o/{smoke.organisation.public_id}/contacts"
    created = browser.post(
        base, {"display_name": "Smoke contact 1", "roles": ["customer"]}, "application/json"
    )
    assert created.status_code == 201, created.json()
    archived = browser.post(f"{base}/{created.json()['id']}/archive")
    assert archived.status_code == 200 and archived.json()["status"] == "archived"
    assert browser.get("/api/v1/training/sessions").status_code == 200
