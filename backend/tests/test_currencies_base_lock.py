"""R-01-T06 — base currency lock after the first posting.

Acceptance: before any posting the base currency can be changed; once a journal has been posted
the change is refused with the reason (the first posted journal), through the service and
through any save of the settings row; the settings API keeps it read-only.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from numo9.audit.models import AuditEvent
from numo9.currencies.base import base_currency_locked, change_base_currency, first_posting
from numo9.currencies.models import OrgCurrency
from numo9.orgsettings.service import get_settings
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.conversion_helpers import posted_entry

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def base(org: Organisation) -> str:
    with org_context(org):
        return get_settings(org).base_currency


def test_change_allowed_before_the_first_posting_and_audited(org: Organisation) -> None:
    assert not base_currency_locked(org)
    change_base_currency(org, "usd")
    assert base(org) == "USD"
    with org_context(org):
        event = AuditEvent.objects.filter(action="orgsettings.organisationsettings.updated").last()
    assert event is not None and event.changes["base_currency"] == ["CAD", "USD"]
    change_base_currency(org, "CAD")
    assert base(org) == "CAD"


def test_change_refused_after_the_first_posting(org: Organisation) -> None:
    entry = posted_entry(org)
    assert first_posting(org).pk == entry.pk and base_currency_locked(org)
    with pytest.raises(ValidationError) as error:
        change_base_currency(org, "USD")
    [problem] = error.value.error_dict["base_currency"]
    assert problem.code == "currencies.base.locked"
    message = str(problem.message) % problem.params
    assert f"journal {entry.number} was posted" in message and "stays CAD" in message
    assert base(org) == "CAD"
    # The same day's no-op is still fine.
    change_base_currency(org, "CAD")


def test_any_save_of_the_settings_row_is_guarded(org: Organisation) -> None:
    posted_entry(org)
    with org_context(org):
        row = get_settings(org)
        row.base_currency = "EUR"
        with pytest.raises(ValidationError) as error:
            row.save()
    assert error.value.error_dict["base_currency"][0].code == "currencies.base.locked"
    assert base(org) == "CAD"


def test_unknown_code_and_enabled_foreign_currency(org: Organisation) -> None:
    with pytest.raises(ValidationError) as error:
        change_base_currency(org, "XYZ")
    assert error.value.error_dict["base_currency"][0].code == "contacts.currency.invalid"
    with org_context(org):
        OrgCurrency(organisation=org, currency="USD").save()
    with pytest.raises(ValidationError) as error:
        change_base_currency(org, "USD")
    assert error.value.error_dict["base_currency"][0].code == "currencies.base.enabled_foreign"
