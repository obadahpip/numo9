"""O-01-T09 — ``seed_practice_services --starter``: five Canadian services, en-CA / fr-CA keys.

Acceptance: the command is idempotent — a re-run creates 0 duplicates; the services come in the
chosen language (French translations of the same messages); the tax code follows the billing
organisation (home-province sales code when registered, out of scope otherwise); the API's
"Add the starter set" does the same.
"""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.test import Client

from numo9.orgsettings.models import OrganisationSettings
from numo9.practice.models import Service
from numo9.practice.starter import STARTER_SET, add_starter_set
from numo9.tenancy.context import org_context
from tests.practice_helpers import registered_books
from tests.workspace_helpers import practice, user

pytestmark = pytest.mark.django_db


def _run(*args: str) -> str:
    out = StringIO()
    call_command("seed_practice_services", *args, stdout=out)
    return out.getvalue()


def test_command_is_idempotent() -> None:
    firm = practice("Lakeview CPA")
    assert "5 services added" in _run("--starter", "--practice", str(firm.public_id))
    assert "0 services added" in _run("--starter", "--practice", str(firm.public_id))
    services = list(Service.objects.for_practice(firm).order_by("code"))
    assert [s.seed_key for s in services] == [s.key for s in STARTER_SET]
    assert [s.code for s in services] == [f"SVC-00{n}" for n in range(1, 6)]
    payroll = next(s for s in services if s.seed_key == "payroll_run")
    assert (payroll.billing_type, payroll.unit_label) == ("per_unit", "employee")
    assert payroll.deliverables[1] == {
        "key": "run",
        "label": "Process the pay run",
        "kind": "task",
        "due_offset_days": 2,
    }
    # A starter service the practice deleted is not brought back.
    payroll.soft_delete()
    assert "0 services added" in _run("--starter", "--all")


def test_french_names_and_registered_tax_code() -> None:
    firm = practice("Cabinet Érable")
    books = registered_books(firm, "Cabinet Érable (livres)")
    with org_context(books):
        OrganisationSettings(
            organisation=books, display_name="Cabinet Érable", physical_province="QC"
        ).save()
    created = add_starter_set(firm, language="fr-ca")
    names = {s.seed_key: s.name for s in created}
    assert names["monthly_bookkeeping"] == "Tenue de livres mensuelle"
    assert names["t4_t4a_slips"] == "Feuillets T4 / T4A"
    assert {s.default_tax_code for s in created} == {"sales.QC.standard"}
    assert {s.category.name for s in created if s.category and s.seed_key == "payroll_run"} == {
        "Paie"
    }


def test_unregistered_practice_gets_out_of_scope() -> None:
    firm = practice("Small Books Co.")
    created = add_starter_set(firm)
    assert {s.default_tax_code for s in created} == {"sales.out_of_scope"}


def test_command_needs_a_target() -> None:
    with pytest.raises(CommandError):
        _run("--starter")
    with pytest.raises(CommandError):
        _run("--practice", "x")


def test_api_adds_the_starter_set_once() -> None:
    admin = user("oa@lakeview.ca")
    firm = practice("Lakeview CPA", admin)
    browser = Client()
    browser.force_login(admin)
    url = f"/api/v1/practice/services/starter?practice={firm.public_id}"
    first = browser.post(url, {"practice": str(firm.public_id)}, content_type="application/json")
    assert first.status_code == 200 and first.json()["count"] == 5
    again = browser.post(url, {"practice": str(firm.public_id)}, content_type="application/json")
    assert again.json()["count"] == 0
