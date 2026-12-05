"""FN-04-T13 (backend of the terms editor) — the payment terms master API: list with the summary
sentence in English and French, add, change (late interest fields), archive; the model's checks
refuse a bad term with the field named and nothing saved; audited; permissions / feature; OpenAPI;
tenant sweep.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.contacts.models import PaymentTerm
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    return {"org": org, "client": client, "url": f"/api/v1/o/{org.public_id}/payment-terms"}


def patch(client: Client, url: str, body: dict[str, Any]) -> Any:
    return client.patch(url, body, content_type="application/json")


def test_list_with_summary_sentences(ctx: dict[str, Any]) -> None:
    response = ctx["client"].get(ctx["url"])
    assert response.status_code == 200, response.content
    rows = {row["code"]: row for row in response.json()["results"]}
    two_ten = rows["2_10_net_30"]
    assert (two_ten["discount_pct"], two_ten["discount_days"], two_ten["days"]) == ("2.00", 10, 30)
    assert two_ten["summary"]["en-ca"] == "2 % off if paid within 10 days, otherwise due in 30 days"
    assert two_ten["summary"]["fr-ca"].startswith("Escompte de 2")
    assert rows["eom"]["summary"]["en-ca"] == "Due at the end of the month"


def test_change_late_interest_and_archive(ctx: dict[str, Any]) -> None:
    client = ctx["client"]
    with org_context(ctx["org"]):
        term = PaymentTerm.objects.get(code="2_10_net_30")
    url = f"{ctx['url']}/{term.public_id}"
    response = patch(
        client,
        url,
        {
            "late_interest_pct": "1.5",
            "late_interest_period": "month",
            "late_interest_grace_days": 15,
            "late_interest_minimum": "5.00",
        },
    )
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["late_interest_annual_pct"] == "18"
    assert body["summary"]["en-ca"] == (
        "2 % off if paid within 10 days, otherwise due in 30 days; "
        "1.5 % per month interest after 15 days' grace, minimum 5.00"
    )
    with org_context(ctx["org"]):
        term.refresh_from_db()
        assert term.late_interest_grace_days == 15
        assert AuditEvent.objects.filter(
            object_type="contacts.PaymentTerm", changes__has_key="late_interest_pct"
        ).exists()
    archived = patch(client, url, {"status": "archived"})
    assert archived.json()["status"] == "archived"
    codes = [row["code"] for row in client.get(ctx["url"]).json()["results"]]
    assert "2_10_net_30" not in codes
    every = client.get(ctx["url"], {"status": "all"}).json()["results"]
    assert "2_10_net_30" in [row["code"] for row in every]


def test_refused_term_names_the_field_and_saves_nothing(ctx: dict[str, Any]) -> None:
    client = ctx["client"]
    with org_context(ctx["org"]):
        term = PaymentTerm.objects.get(code="net_30")
    url = f"{ctx['url']}/{term.public_id}"
    response = patch(client, url, {"late_interest_pct": "8.5", "late_interest_period": "month"})
    assert response.status_code == 400
    assert response.json()["code"] == "contacts.payment_term.invalid"
    assert "late_interest_pct" in response.json()["errors"]
    window = patch(client, url, {"discount_pct": "2", "discount_days": 30})
    assert "discount_days" in window.json()["errors"]
    with org_context(ctx["org"]):
        term.refresh_from_db()
        assert term.late_interest_pct == 0 and term.discount_pct == 0


def test_add_a_term(ctx: dict[str, Any]) -> None:
    client = ctx["client"]
    made = client.post(
        ctx["url"],
        {
            "name_i18n": {"en-ca": "Net 45, 2 %/mo", "fr-ca": "Net 45, 2 %/mois"},
            "terms_type": "days_after_document",
            "days": 45,
            "late_interest_pct": "2",
            "late_interest_period": "month",
        },
        content_type="application/json",
    )
    assert made.status_code == 201, made.content
    assert made.json()["summary"]["en-ca"] == "Due in 45 days; 2 % per month interest"
    unnamed = client.post(ctx["url"], {"days": 10}, content_type="application/json")
    assert unnamed.status_code == 400 and "name_i18n" in unnamed.json()["errors"]
    taken = client.post(
        ctx["url"], {"name_i18n": {"en-ca": "Net 30"}}, content_type="application/json"
    )
    assert taken.status_code == 400


def test_employee_reads_but_cannot_change(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("lee@maple.ca", name="Lee")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    client = Client()
    client.force_login(clerk)
    listed = client.get(ctx["url"])
    if listed.status_code == 200:  # employees may see contacts
        term = listed.json()["results"][0]
        refused = patch(client, f"{ctx['url']}/{term['id']}", {"days": 20})
        assert refused.status_code == 403
    else:
        assert listed.status_code == 403


def test_openapi_and_sweep(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "/api/v1/o/{org}/payment-terms" in paths
    assert "/api/v1/o/{org}/payment-terms/{public_id}" in paths
    results = run_sweep(urlconf="tests.contacts_terms_sweep_urls")
    assert len(results) == 2
    assert [r.problems for r in results if not r.ok] == []
