"""O-01-T02 — ``PracticeOwnedModel`` base and its practice-scoped manager.

Acceptance: the base model is used by practice tables (``practice.PracticeSettings``) and the
manager filters by the active practice — no practice, no query; another practice's rows are never
returned; ``create`` fills the practice and refuses another; ``for_practice`` / ``unscoped``
(reason required) are the explicit ways round. The A-01-T08 check accepts practice-owned models
without allow-listing them.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from numo9.practice.models import PracticeSettings
from numo9.practice.settings import billing_organisation, set_billing_organisation, settings_for
from numo9.tenancy.checks import PLATFORM_MODELS, models_violating_org_ownership
from numo9.tenancy.context import TenantContextMissing, current_practice, practice_context
from numo9.tenancy.models import PracticeOwnedModel
from tests.workspace_helpers import client_org, practice, user

pytestmark = pytest.mark.django_db


def test_practice_tables_inherit_the_base_and_pass_the_tenancy_check() -> None:
    from django.apps import apps

    assert issubclass(PracticeSettings, PracticeOwnedModel)
    assert "practice.PracticeSettings" not in PLATFORM_MODELS
    assert models_violating_org_ownership([apps.get_app_config("practice")], ("numo9.",)) == []


def test_context_is_restored() -> None:
    firm = practice("Lakeview CPA")
    assert current_practice() is None
    with practice_context(firm):
        assert current_practice() == firm
        with practice_context(None):
            assert current_practice() is None
        assert current_practice() == firm
    assert current_practice() is None


def test_manager_filters_by_the_active_practice() -> None:
    firm, rival = practice("Lakeview CPA"), practice("Rival LLP")
    mine, theirs = settings_for(firm), settings_for(rival)
    with pytest.raises(TenantContextMissing):
        list(PracticeSettings.objects.all())
    with practice_context(firm):
        assert list(PracticeSettings.objects.all()) == [mine]
        assert not PracticeSettings.objects.filter(pk=theirs.pk).exists()
    with practice_context(rival):
        assert list(PracticeSettings.objects.all()) == [theirs]
    assert list(PracticeSettings.objects.for_practice(firm)) == [mine]
    with pytest.raises(ValueError):
        PracticeSettings.objects.unscoped(reason=" ")
    assert set(
        PracticeSettings.objects.unscoped(reason="test").filter(pk__in=[mine.pk, theirs.pk])
    ) == {mine, theirs}


def test_create_fills_the_practice_and_refuses_another() -> None:
    firm, rival = practice("Lakeview CPA"), practice("Rival LLP")
    with pytest.raises(TenantContextMissing):
        PracticeSettings.objects.create()
    with practice_context(firm):
        row = PracticeSettings.objects.create()
        assert row.practice == firm
        with pytest.raises(ValueError):
            PracticeSettings.objects.create(practice=rival)


def test_soft_delete_and_restore_keep_the_row() -> None:
    row = settings_for(practice("Lakeview CPA"))
    row.soft_delete()
    first = row.deleted_at
    row.soft_delete()
    assert row.is_deleted and row.deleted_at == first
    row.restore()
    row.refresh_from_db()
    assert not row.is_deleted


def test_settings_for_is_idempotent_and_billing_organisation_must_be_served() -> None:
    admin = user("oa@lakeview.ca")
    firm = practice("Lakeview CPA", admin)
    books = client_org(firm, "Lakeview CPA (books)")
    stranger = client_org(None, "Not a client Inc.")
    assert settings_for(firm).pk == settings_for(firm).pk
    assert billing_organisation(firm) is None
    with pytest.raises(ValidationError) as refused:
        set_billing_organisation(firm, stranger)
    assert refused.value.error_dict["billing_organisation"][0].code == (
        "practice.settings.billing_not_served"
    )
    set_billing_organisation(firm, books)
    assert billing_organisation(firm) == books
