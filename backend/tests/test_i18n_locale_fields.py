"""Locale fields of users and organisations (X-01-T03, ADR-0021).

Acceptance: the migration applies forward and backward on a database with organisations, and
existing organisations keep their language (``locale`` copied into both new defaults).
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from numo9.accounts.models import Locale, User
from numo9.tenancy.models import Organisation

BEFORE = ("tenancy", "0008_practice_province")
AFTER = ("tenancy", "0009_organisation_language_defaults")
NEW_COLUMNS = {"default_ui_locale", "default_document_locale", "qc_contacts_default_fr"}


def _columns() -> set[str]:
    with connection.cursor() as cursor:
        return {
            c.name
            for c in connection.introspection.get_table_description(cursor, "tenancy_organisation")
        }


@pytest.mark.django_db(transaction=True)
def test_migration_applies_forward_and_backward_and_keeps_each_organisations_language() -> None:
    french = Organisation.objects.create(name="Boulangerie Laval inc.", locale=Locale.FR_CA)
    english = Organisation.objects.create(name="Maple Leaf Supply Ltd.")
    executor = MigrationExecutor(connection)
    executor.migrate([BEFORE])
    assert not NEW_COLUMNS & _columns()
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate([AFTER])
    assert _columns() >= NEW_COLUMNS
    rows = {
        row[0]: row[1:]
        for row in Organisation.objects.values_list(
            "pk", "default_ui_locale", "default_document_locale", "qc_contacts_default_fr"
        )
    }
    assert rows[french.pk] == ("fr-ca", "fr-ca", True)
    assert rows[english.pk] == ("en-ca", "en-ca", True)
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
    assert _columns() >= NEW_COLUMNS


@pytest.mark.django_db
def test_fields_accept_only_the_two_locales() -> None:
    org = Organisation.objects.create(name="Atelier Gaspé")
    assert (org.default_ui_locale, org.default_document_locale, org.qc_contacts_default_fr) == (
        Locale.EN_CA,
        Locale.EN_CA,
        True,
    )
    org.default_document_locale = "de-de"
    with pytest.raises(ValidationError):
        org.full_clean()
    with transaction.atomic(), pytest.raises(IntegrityError):
        Organisation.objects.filter(pk=org.pk).update(default_ui_locale="ar")


@pytest.mark.django_db
def test_user_locale_exists_with_the_same_choices() -> None:
    field = User._meta.get_field("locale")
    assert [value for value, _ in field.choices] == ["en-ca", "fr-ca"]  # type: ignore[union-attr]
    user = User.objects.create_user(email="dana@example.ca", password="x" * 16, name="Dana")
    assert user.locale == Locale.EN_CA
