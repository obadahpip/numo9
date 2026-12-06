"""N-08-T04 — transmitter settings (transmitter number, type, contact) on the organisation's
payroll settings.

Acceptance: saved (PUT then GET returns the values; one row per organisation, audited). Also:
prefill from the organisation settings, the number formats of the T619 (MM + 6 digits, BN15, BN9,
trust, NR4), CRA lengths, North American telephone split into area code and number, refusals as
400 with every field, permissions per role, 402 without Payroll, OpenAPI, tenant sweep.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from numo9.yearend.models import TransmitterSettings, YearendError, transmitter_number_kind
from tests.entitlement_helpers import package, subscribe
from tests.journal_helpers import people
from tests.yearend_helpers import employer

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = employer()
    client = Client()
    client.force_login(people(org)["owner"])
    return {
        "org": org,
        "client": client,
        "url": f"/api/v1/o/{org.public_id}/payroll/year-end/transmitter",
    }


def put(c: Client, url: str, body: Any) -> Any:
    return c.put(url, body, content_type="application/json")


def test_prefilled_then_saved(ctx: dict[str, Any]) -> None:
    c, url = ctx["client"], ctx["url"]
    first = c.get(url).json()
    assert first["saved"] is False and first["complete"] is False
    assert first["transmitter_name"] == "Maple & Pine Supply Co. Ltd."
    assert first["contact_email"] == "hr@mapleandpine.ca"
    assert first["missing"] == ["transmitter_number", "contact_name"]
    assert {o["value"] for o in first["choices"]["transmitter_type"]} == {"own", "service_provider"}
    saved = put(
        c,
        url,
        {
            "transmitter_number": "mm 123456",
            "transmitter_type": "own",
            "language": "F",
            "contact_name": "  Omar   Haddad ",
            "contact_phone": "(416) 555-0100",
            "contact_extension": "204",
        },
    )
    assert saved.status_code == 200, saved.json()
    body = c.get(url).json()
    assert body["saved"] and body["complete"] and body["missing"] == []
    assert body["transmitter_number"] == "MM123456" and body["number_kind"] == "mm"
    assert body["contact_name"] == "Omar Haddad" and body["contact_phone"] == "+14165550100"
    assert body["language"] == "F" and body["contact_extension"] == "204"
    put(c, url, {"transmitter_number": "123456789RP0001"})
    with org_context(ctx["org"]):
        row = TransmitterSettings.objects.get()
        assert (
            row.number_kind == "bn15" and row.area_code == "416" and row.phone_number == "555-0100"
        )
        assert TransmitterSettings.objects.count() == 1
        actions = list(
            AuditEvent.objects.unscoped(reason="test")
            .filter(object_type="yearend.TransmitterSettings", object_id=str(row.public_id))
            .order_by("id")
            .values_list("action", flat=True)
        )
    assert actions == ["yearend.transmittersettings.created", "yearend.transmittersettings.updated"]


def test_refusals_list_every_field(ctx: dict[str, Any]) -> None:
    r = put(
        ctx["client"],
        ctx["url"],
        {
            "transmitter_number": "MM12345",
            "contact_name": "X" * 36,
            "contact_phone": "+44 20 7946 0958",
            "contact_extension": "12a",
            "transmitter_type": "vendor",
            "language": "D",
        },
    )
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "yearend.transmitter.invalid"
    assert set(body["errors"]) == {
        "transmitter_number",
        "contact_name",
        "contact_phone",
        "contact_extension",
        "transmitter_type",
        "language",
    }
    assert "MM followed by 6 digits" in body["errors"]["transmitter_number"][0]
    with org_context(ctx["org"]):
        assert TransmitterSettings.objects.count() == 0


@pytest.mark.parametrize(
    ("number", "kind"),
    [
        ("MM123456", "mm"),
        ("123456789RP0001", "bn15"),
        ("123456789", "bn9"),
        ("T12345678", "trust"),
        ("NRA123456", "nr4"),
        ("123456789rp0001", None),
        ("MM1234567", None),
    ],
)
def test_number_formats(number: str, kind: str | None) -> None:
    assert transmitter_number_kind(number) == kind


def test_model_refuses_bad_values() -> None:
    org = employer()
    with org_context(org), pytest.raises(YearendError) as error:
        TransmitterSettings(organisation=org, transmitter_number="ZZ").save()
    assert error.value.error_dict["transmitter_number"][0].code == "yearend.transmitter.number"


def test_permissions_per_role(ctx: dict[str, Any]) -> None:
    c, url = ctx["client"], ctx["url"]
    payroll = User.objects.create_user("pay@mapleandpine.ca", name="Pay")
    OrganisationMember.objects.create(organisation=ctx["org"], user=payroll, role="payroll")
    employee = User.objects.create_user("emp@mapleandpine.ca", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    c.force_login(payroll)
    assert c.get(url).status_code == 200
    assert put(c, url, {"contact_name": "Pay"}).status_code == 200
    c.force_login(employee)
    assert c.get(url).status_code == 403
    assert put(c, url, {"contact_name": "Emp"}).status_code == 403


def test_402_without_payroll(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    read = ctx["client"].get(ctx["url"])
    assert read.status_code == 402 and read.json()["feature"] == "payroll.yearend.read"
    write = put(ctx["client"], ctx["url"], {})
    assert write.status_code == 402 and write.json()["feature"] == "payroll.yearend.write"


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "/api/v1/o/{org}/payroll/year-end/transmitter" in paths
    results = run_sweep(urlconf="tests.yearend_sweep_urls")
    assert [r.problems for r in results if not r.ok] == []
