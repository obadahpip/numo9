"""M-05-T10 — APIs + feature key hr.documents (payroll.hr_documents.*); tenant sweep.

Acceptance: the sweep passes (another organisation's template or letter is a 404 on every verb,
all 8 HR documents routes). Also: template create (custom, and the other-language variant of a
built-in sharing its i18n key), archive (generated letters keep it), restore (un-archive, or a
built-in's original text as a new version, 409 otherwise or when the name is taken again),
permissions per role, 402 on read and write without Payroll, every route in the OpenAPI schema.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from tests.entitlement_helpers import package, subscribe
from tests.hrdocs_helpers import employer, staff
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
ROUTES = (
    "letters",
    "letters/check",
    "letters/{public_id}",
    "templates",
    "templates/preview",
    "templates/{public_id}",
    "templates/{public_id}/restore",
    "fields",
    # Policy library (M-05-T09).
    "policies",
    "policies/{public_id}",
    "policies/{public_id}/versions",
    "policies/{public_id}/remind",
    "policy-versions/{public_id}",
    "policy-versions/{public_id}/publish",
)


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = employer()
    data = staff(org)
    client = Client()
    client.force_login(people(org)["owner"])
    return {"org": org, "client": client, "base": f"/api/v1/o/{org.public_id}/hr-documents", **data}


def post(c: Client, url: str, body: Any = None) -> Any:
    return c.post(url, body or {}, content_type="application/json")


def test_create_archive_restore(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    builtins = {
        r["key"]: r
        for r in c.get(f"{base}/templates").json()["results"]
        if r["language"] == "en-ca"
    }
    custom = post(
        c,
        f"{base}/templates",
        {"name": "Remote work agreement", "body": "Dear {{ worker.first_name }},"},
    )
    assert custom.status_code == 201
    made = custom.json()
    assert made["key"] == "remote_work_agreement" and made["letter_type"] == "other"
    assert made["is_builtin"] is False and made["version"] == 1
    bad = post(c, f"{base}/templates", {"name": "Bad", "body": "{{ worker.bank_account }}"})
    assert bad.status_code == 400 and "never merged" in bad.json()["body"][0]
    dup = post(c, f"{base}/templates", {"name": "Remote work agreement"})
    assert dup.status_code == 400
    # a variant of a template in the other language shares its key
    french = post(
        c,
        f"{base}/templates",
        {"key": made["key"], "language": "fr-ca", "name": "Entente de télétravail"},
    ).json()
    assert french["key"] == made["key"] and french["language"] == "fr-ca"
    # the French slot of a built-in already exists (M-05-T11): a second one is refused
    slot = post(
        c, f"{base}/templates", {"key": "employment_offer", "language": "fr-ca", "name": "X"}
    )
    assert slot.status_code == 400
    # archive, then restore
    assert c.delete(f"{base}/templates/{made['id']}").status_code == 204
    assert made["id"] not in {r["id"] for r in c.get(f"{base}/templates").json()["results"]}
    archived = c.get(f"{base}/templates", {"archived": "true"}).json()["results"]
    assert [r["archived"] for r in archived if r["id"] == made["id"]] == [True]
    assert c.get(f"{base}/templates/{made['id']}").status_code == 404
    again = post(c, f"{base}/templates", {"name": "Remote work agreement"}).json()
    taken = post(c, f"{base}/templates/{made['id']}/restore")
    assert taken.status_code == 409 and taken.json()["code"] == "hrdocs.template.name_taken"
    c.delete(f"{base}/templates/{again['id']}")
    back = post(c, f"{base}/templates/{made['id']}/restore")
    assert back.status_code == 200 and back.json()["archived"] is False
    nothing = post(c, f"{base}/templates/{made['id']}/restore")
    assert nothing.status_code == 409
    # a built-in gets its original text back as a new version
    offer = builtins["employment_offer"]
    c.patch(
        f"{base}/templates/{offer['id']}", {"body": "Changed."}, content_type="application/json"
    )
    reset = post(c, f"{base}/templates/{offer['id']}/restore").json()
    assert reset["body"] == offer["body"] and reset["version"] == 3


def test_permissions_per_role(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    offer = c.get(f"{base}/templates").json()["results"][0]
    payroll = User.objects.create_user("pay@mapleandpine.ca", name="Pay")
    OrganisationMember.objects.create(organisation=ctx["org"], user=payroll, role="payroll")
    employee = User.objects.create_user("emp@mapleandpine.ca", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    c.force_login(payroll)
    assert c.get(f"{base}/templates").status_code == 200
    assert c.get(f"{base}/fields").status_code == 200
    assert post(c, f"{base}/templates", {"name": "X"}).status_code == 403
    assert c.delete(f"{base}/templates/{offer['id']}").status_code == 403
    c.force_login(employee)
    assert c.get(f"{base}/templates").status_code == 403
    assert c.get(f"{base}/letters").status_code == 403


def test_402_on_read_and_write_without_payroll(ctx: dict[str, Any]) -> None:
    subscribe(ctx["org"], package("accounting_only", ["accounting"]))
    c, base = ctx["client"], ctx["base"]
    read = c.get(f"{base}/templates")
    assert read.status_code == 402 and read.json()["feature"] == "payroll.hr_documents.read"
    write = post(c, f"{base}/templates", {"name": "X"})
    assert write.status_code == 402 and write.json()["feature"] == "payroll.hr_documents.write"


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in ROUTES:
        assert f"/api/v1/o/{{org}}/hr-documents/{route}" in paths, route
    results = run_sweep(urlconf="tests.hrdocs_sweep_urls")
    assert len(results) == len(ROUTES)
    assert [r.problems for r in results if not r.ok] == []
