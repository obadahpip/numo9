"""G-04-T07 — the QST returns API ``/api/v1/o/<org>/tax/returns/qst``: list the QST
registrations and their returns, generate a QST period's return (a GST/HST period refused); the
shared ``tax/returns/<id>/…`` actions work on it with the FPZ-500 lines (entries on 204, 207,
210, 211 only; drill on its lines), plus the checklist and tie-out. Feature key
``tax.returns``; an employee is refused; the routes are in the OpenAPI schema; an organisation
outside Quebec gets an empty list (hidden, not gated); the tenant sweep and the permission and
feature-key checks pass."""

from __future__ import annotations

from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client
from django.utils import translation

from numo9.accounts.models import User
from numo9.tax.return_lines import layout
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.qst_helpers import june_qst_books

pytestmark = pytest.mark.django_db


def _client(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def _post(client: Client, url: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(url, body or {}, content_type="application/json")


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = june_qst_books()
    org = books["org"]
    return {
        **books,
        "owner_client": _client(books["owner"]),
        "adviser_client": _client(books["adviser"]),
        "api": f"/api/v1/o/{org.public_id}/tax/returns",
    }


def test_generate_work_and_file_a_qst_return(ctx: dict[str, Any]) -> None:
    owner, adviser, api = ctx["owner_client"], ctx["adviser_client"], ctx["api"]
    listed = owner.get(f"{api}/qst")
    assert listed.status_code == 200
    assert [r["number"] for r in listed.json()["registrations"]] == ["1234567890TQ0001"]
    assert listed.json()["returns"] == []

    made = _post(owner, f"{api}/qst", {"period": str(ctx["period"].public_id)})
    assert made.status_code == 201, made.content
    body = made.json()
    assert (body["registration_type"], body["form"]["code"]) == ("qst", "FPZ-500")
    assert body["form"]["confirmed"] is False
    lines = {r["line"]: r for r in body["lines"]}
    assert list(lines) == [
        "101", "203", "204", "205", "206", "207", "208", "209",
        "210", "211", "212", "213", "214", "215",
    ]  # fmt: skip
    assert (lines["203"]["amount"], lines["206"]["amount"], lines["209"]["amount"]) == (
        "99.75",
        "44.89",
        "54.86",
    )
    assert lines["203"]["drill"] and lines["210"]["entry"] and lines["204"]["entry"]
    assert lines["205"]["total"] and not lines["215"]["total"]
    assert lines["203"]["label"] == "QST collected or collectible"
    url = f"{api}/{body['id']}"

    with translation.override("fr-ca"), org_context(ctx["org"]):
        french = {r["line"]: r["label"] for r in layout(ctx["period"])}
    assert french["203"] == "TVQ perçue ou à percevoir"  # Revenu Québec's French label

    bad = _post(owner, f"{url}/recalculate", {"entries": {"110": "1.00"}})  # a GST34 line
    assert bad.status_code == 400
    again = _post(owner, f"{url}/recalculate", {"entries": {"210": "20.00"}})
    assert again.status_code == 200, again.content
    assert {r["line"]: r["amount"] for r in again.json()["lines"]}["215"] == "34.86"

    drill = owner.get(f"{url}/drill", {"line": "203"}).json()["documents"]
    assert [d["amount"] for d in drill] == ["99.75"]
    assert owner.get(f"{url}/drill", {"line": "103"}).status_code == 400

    ready = owner.get(f"{url}/checklist").json()
    assert ready["ready"] is True and ready["difference"] == "0.00"
    tie = owner.get(f"{url}/tie-out").json()
    assert tie["ties"] is True and tie["rows"][0]["key"] == "control:qst_payable"

    _post(adviser, f"{url}/review")
    filed = _post(owner, f"{url}/file", {"confirmation_no": "RQ-0615", "filed_on": "2026-07-28"})
    assert filed.status_code == 200, filed.content
    assert (filed.json()["status"], filed.json()["period"]["locked"]) == ("filed", True)
    returned = owner.get(f"{api}/qst").json()["returns"]
    assert [r["id"] for r in returned] == [body["id"]]
    # GST/HST list stays the GST/HST list too, and the shared list holds both types
    assert owner.get(api).json()["returns"][0]["registration_type"] == "qst"


def test_a_gst_period_is_refused_on_the_qst_route(ctx: dict[str, Any]) -> None:
    made = _post(
        ctx["owner_client"], f"{ctx['api']}/qst", {"period": str(ctx["gst_period"].public_id)}
    )
    assert (made.status_code, made.json()["code"]) == (422, "tax.return.not_qst")
    missing = "00000000-0000-0000-0000-000000000000"
    assert _post(ctx["owner_client"], f"{ctx['api']}/qst", {"period": missing}).status_code == 404


def test_outside_quebec_the_list_is_empty_not_gated() -> None:
    org = Organisation.objects.create(name="Ontario Only Ltd.")
    owner = User.objects.create_user("o@ontario.ca", name="O")
    OrganisationMember.objects.create(organisation=org, user=owner, role="owner")
    answer = _client(owner).get(f"/api/v1/o/{org.public_id}/tax/returns/qst")
    assert answer.status_code == 200
    assert answer.json() == {"registrations": [], "returns": []}


def test_an_employee_is_refused_and_the_checks_pass(ctx: dict[str, Any]) -> None:
    employee = User.objects.create_user("emp@laval.ca", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    client = _client(employee)
    assert client.get(f"{ctx['api']}/qst").status_code == 403
    assert (
        _post(client, f"{ctx['api']}/qst", {"period": str(ctx["period"].public_id)}).status_code
        == 403
    )
    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    text = schema.getvalue()
    for path in (
        "/api/v1/o/{org}/tax/returns/qst",
        "/api/v1/o/{org}/tax/returns/{public_id}/checklist",
        "/api/v1/o/{org}/tax/returns/{public_id}/tie-out",
    ):
        assert path in text
    out = StringIO()
    call_command("tenant_sweep", stdout=out)
    assert "tax/returns/qst" in out.getvalue()
    call_command("permission_check", stdout=StringIO())
    call_command("check_feature_keys", stdout=StringIO())
