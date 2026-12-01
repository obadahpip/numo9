"""FN-03-T13 — loan posting APIs under ``/api/v1/o/<org>/finance/``: ``loans/{id}/postings``,
``/posting-settings``, ``/post-line``, ``/bank-suggestions``, ``/confirm-bank-match``,
``/statement-match``, ``/statement-interest``, the organisation's ``bank-suggestions`` (a bank line)
and ``settings``.

Acceptance: values are the services' (post now 201 once then 200; held 409 with the lock's
message; postings sections and tie-out; suggestions and confirmation of a bank line with its
difference; a lender statement uploaded and matched; LOC statement interest with its variance;
settings); a view-only role reads but can't post (403); 402 without the Finance product; every
route in the OpenAPI schema; the tenant sweep is clean (test_finance_loans_api).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from numo9.accounts.models import User
from numo9.orgsettings.models import LockDate
from numo9.rbac.models import Role, RoleAssignment, RolePermission, RoleScope
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.entitlement_helpers import package, subscribe
from tests.finance_helpers import chart_org
from tests.journal_helpers import people
from tests.loan_posting_helpers import active_car_loan, chequing, import_lines

pytestmark = pytest.mark.django_db
FIXTURE = Path(__file__).parent / "fixtures" / "finance" / "lender_statements" / "rbc_vl_0418.csv"


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    loan = active_car_loan(org)
    return {
        "org": org,
        "client": client,
        "loan": loan,
        "base": f"/api/v1/o/{org.public_id}/finance",
        "url": f"/api/v1/o/{org.public_id}/finance/loans/{loan.public_id}",
    }


def post(client: Client, url: str, data: dict[str, Any] | None = None) -> Any:
    return client.post(url, data or {}, content_type="application/json")


def patch(client: Client, url: str, data: dict[str, Any]) -> Any:
    return client.patch(url, data, content_type="application/json")


def test_post_now_and_the_postings_tab(ctx: dict[str, Any]) -> None:
    client, url = ctx["client"], ctx["url"]
    first = post(client, f"{url}/post-line", {"n": 1})
    assert first.status_code == 201, first.content
    body = first.json()
    assert (body["n"], body["status"], body["source"]) == (1, "posted", "manual")
    assert (body["payment"], body["interest"], body["principal"]) == ("692.88", "203.88", "489.00")
    assert body["entry"]["label"].startswith("JE-")
    again = post(client, f"{url}/post-line", {"n": 1})
    assert again.status_code == 200 and again.json()["id"] == body["id"]

    with org_context(ctx["org"]):
        LockDate(organisation=ctx["org"], module="gl", level="everyone", date="2027-01-31").save()
    held = post(client, f"{url}/post-line", {"n": 2})
    assert held.status_code == 409
    assert held.json()["code"] == "finance.posting.held"
    assert "The General ledger lock date is 2027-01-31" in held.json()["detail"]

    tab = client.get(f"{url}/postings", {"as_of": "2027-02-20"}).json()
    assert tab["loan"]["posting_mode"] == "bank_match" and tab["count"] == 60
    assert [p["n"] for p in tab["posted"]] == [1]
    assert [p["n"] for p in tab["held"]] == [2] and tab["held"][0]["hold_message"]
    assert [u["n"] for u in tab["upcoming"]] == [3, 4, 5, 6, 7, 8]
    assert tab["tieout"] == {
        "ledger": "34511.00",
        "schedule": "34511.00",
        "difference": "0.00",
        "last_posted": 1,
        "account": tab["tieout"]["account"],
    }
    assert tab["settings"] == {"accrue_loan_interest": True}
    assert post(client, f"{url}/post-line", {"n": 99}).status_code == 409


def test_settings(ctx: dict[str, Any]) -> None:
    client, url, base = ctx["client"], ctx["url"], ctx["base"]
    changed = patch(
        client,
        f"{url}/posting-settings",
        {"posting_mode": "auto", "overdue_grace_days": 3, "late_fee_amount": "25.00"},
    )
    assert changed.status_code == 200, changed.content
    assert changed.json() == {
        "posting_mode": "auto",
        "overdue_grace_days": 3,
        "late_fee_amount": "25.00",
    }
    assert patch(client, f"{url}/posting-settings", {"posting_mode": "often"}).status_code == 400
    assert client.get(f"{base}/settings").json() == {"accrue_loan_interest": True}
    off = patch(client, f"{base}/settings", {"accrue_loan_interest": False})
    assert off.status_code == 200 and off.json() == {"accrue_loan_interest": False}


def test_bank_suggestions_and_confirmation(ctx: dict[str, Any]) -> None:
    client, url, base, org = ctx["client"], ctx["url"], ctx["base"], ctx["org"]
    (line,) = import_lines(org, chequing(org), [("2026-12-02", "RBC LOAN PMT 0418", "-742.88")])
    found = client.get(f"{base}/bank-suggestions", {"statement_line": str(line.public_id)}).json()
    (card,) = found["results"]
    assert card["payment"]["n"] == 1 and card["difference"] == "50.00"
    listed = client.get(f"{url}/bank-suggestions", {"as_of": "2026-12-03"}).json()["results"]
    assert [s["bank_line"]["id"] for s in listed] == [str(line.public_id)]
    assert client.get(f"{base}/bank-suggestions").status_code == 400

    refused = post(
        client, f"{url}/confirm-bank-match", {"n": 1, "statement_line": str(line.public_id)}
    )
    assert refused.status_code == 409
    assert refused.json()["code"] == "finance.posting.difference_choice_required"
    done = post(
        client,
        f"{url}/confirm-bank-match",
        {"n": 1, "statement_line": str(line.public_id), "difference": "extra"},
    )
    assert done.status_code == 201, done.content
    assert done.json()["version"] == 2 and done.json()["posting"]["extra"] == "50.00"
    assert done.json()["posting"]["statement_line"] == str(line.public_id)


def test_lender_statement_match(ctx: dict[str, Any]) -> None:
    client, url = ctx["client"], ctx["url"]
    assert client.get(f"{url}/statement-match").json() == {"statement": None, "match": None}
    upload = SimpleUploadedFile("rbc.csv", FIXTURE.read_bytes(), content_type="text/csv")
    made = client.post(f"{url}/statement-match", {"file": upload})
    assert made.status_code == 201, made.content
    body = made.json()
    assert body["statement"]["source"] == "csv" and body["match"]["differences"] == 2
    assert body["match"]["summary"].startswith(
        "The lender's statement shows a balance of $33,526.68, but the schedule shows $33,524.43"
    )
    latest = client.get(f"{url}/statement-match").json()
    assert latest["statement"]["id"] == body["statement"]["id"]
    reviewed = patch(client, f"{url}/statement-match", {"statement": body["statement"]["id"]})
    assert reviewed.status_code == 200 and reviewed.json()["reviewed_at"]
    typed = post(
        client, f"{url}/statement-match", {"rows": [{"date": "2026-12-01", "balance": "34511"}]}
    )
    assert typed.status_code == 201 and typed.json()["match"]["differences"] == 0
    bad = client.post(f"{url}/statement-match", {"file": SimpleUploadedFile("s.pdf", b"%PDF-1.7")})
    assert bad.status_code == 400 and bad.json()["code"] == "finance.lender_statement.file_type"


def test_view_only_role_reads_but_cannot_post(ctx: dict[str, Any]) -> None:
    org, url = ctx["org"], ctx["url"]
    viewer = User.objects.create_user("vic@maple.ca", name="Vic")
    OrganisationMember.objects.create(organisation=org, user=viewer, role="employee")
    role = Role.objects.create(scope=RoleScope.ORGANISATION, name="Loan viewer", organisation=org)
    RolePermission.objects.create(role=role, permission="finance.loans.view")
    RoleAssignment.objects.create(role=role, user=viewer, organisation=org)
    client = Client()
    client.force_login(viewer)
    assert client.get(f"{url}/postings").status_code == 200
    assert client.get(f"{url}/bank-suggestions").status_code == 200
    assert post(client, f"{url}/post-line", {"n": 1}).status_code == 403
    assert patch(client, f"{url}/posting-settings", {"posting_mode": "auto"}).status_code == 403


def test_402_without_the_finance_product(ctx: dict[str, Any]) -> None:
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(ctx["org"], package("starter", ["accounting", "tax"], "Starter"))
    client, url = ctx["client"], ctx["url"]
    for response in (
        client.get(f"{url}/postings"),
        post(client, f"{url}/post-line", {"n": 1}),
        client.get(f"{ctx['base']}/settings"),
    ):
        assert response.status_code == 402, response.content


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for tail in (
        "/postings",
        "/posting-settings",
        "/post-line",
        "/bank-suggestions",
        "/confirm-bank-match",
        "/statement-match",
        "/statement-interest",
    ):
        assert f"/api/v1/o/{{org}}/finance/loans/{{public_id}}{tail}" in paths
    assert "/api/v1/o/{org}/finance/bank-suggestions" in paths
    assert "/api/v1/o/{org}/finance/settings" in paths
