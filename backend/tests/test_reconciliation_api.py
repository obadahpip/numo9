"""F-05-T11 — API ``/api/v1/o/<org>/bank-accounts/<id>/reconcile/*``: settings, lines,
suggestions, find, match (and find & match), split, create-from-line, unreconcile, report;
permissions ``accounting.banking.view`` / ``.reconcile`` / ``.manage``; features
``accounting.banking.read`` / ``.write``; OpenAPI.

Acceptance: the router/tenant sweep passes with the new endpoints. Also the whole flow through
the API, the refusal bodies (422 with the difference, 403 naming the lock, 409 disabled) and the
RBAC / package / tenancy checks."""

from __future__ import annotations

import datetime as dt
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.accounts.models import User
from numo9.catalogue import drf as catalogue_drf
from numo9.orgsettings.models import LockDate
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember
from tests.reconciliation_helpers import books, invoice, ledger_ref, line, money

pytestmark = pytest.mark.django_db


@pytest.fixture
def made() -> dict[str, Any]:
    return books()


@pytest.fixture
def owner(made: dict[str, Any]) -> Client:
    client = Client()
    client.force_login(made["owner"])
    return client


def url(made: dict[str, Any], suffix: str, bank: Any = None) -> str:
    account = (bank or made["bank"]).public_id
    return f"/api/v1/o/{made['org'].public_id}/bank-accounts/{account}/reconcile/{suffix}"


def send(client: Client, path: str, payload: dict[str, Any], method: str = "post") -> Any:
    return getattr(client, method)(path, payload, content_type="application/json")


def test_settings(made: dict[str, Any], owner: Client) -> None:
    assert owner.get(url(made, "settings")).json()["enabled"] is True
    changed = send(
        owner,
        url(made, "settings"),
        {"opening_balance": "100.00", "opening_date": "2026-05-31", "date_window": 5},
        "patch",
    )
    assert changed.status_code == 200, changed.json()
    assert changed.json() == {
        "enabled": True,
        "opening_balance": "100.00",
        "opening_date": "2026-05-31",
        "date_window": 5,
    }
    missing = send(owner, url(made, "settings"), {"opening_date": None}, "patch")
    assert (missing.status_code, missing.json()["code"]) == (
        400,
        "banking.reconcile.opening_date_required",
    )


def test_suggest_match_unreconcile_report(made: dict[str, Any], owner: Client) -> None:
    received = money(made, "receive", "500.00")
    stmt = line(made, "500.00", "DEPOSIT")
    lines = owner.get(url(made, "lines")).json()
    assert lines["counts"] == {"reconciled": 0, "unreconciled": 1, "total": 1}
    assert lines["results"][0]["id"] == str(stmt.public_id)
    one = owner.get(url(made, f"suggestions?line={stmt.public_id}")).json()
    (top,) = one["suggestions"]
    assert top["ledger_line"]["ref"] == ledger_ref(made, received) and top["score"] >= 70
    batch = owner.get(url(made, "suggestions")).json()["results"]
    assert [r["line"]["id"] for r in batch] == [str(stmt.public_id)]

    matched = send(
        owner,
        url(made, "match"),
        {"statement_lines": [str(stmt.public_id)], "ledger_lines": [top["ledger_line"]["ref"]]},
    )
    assert matched.status_code == 201, matched.json()
    body = matched.json()
    assert (body["kind"], body["total"], body["matched_by"]["name"]) == (
        "one_to_one",
        "500.00",
        "Dana Lee",
    )
    assert body["statement_lines"][0]["reconciled"] is True
    done = owner.get(url(made, "lines?state=reconciled")).json()
    assert done["results"][0]["match"] == body["id"] and done["counts"]["reconciled"] == 1
    report = owner.get(url(made, "report?as_of=2026-06-30")).json()
    assert report["reconciled_balance"] == report["statement_balance"] == "500.00"
    assert report["difference"] == "0.00"

    blank = send(owner, url(made, "unreconcile"), {"match": body["id"], "reason": ""})
    assert (blank.status_code, blank.json()["code"]) == (400, "banking.reconcile.reason_required")
    undone = send(owner, url(made, "unreconcile"), {"match": body["id"], "reason": "Oops"})
    assert undone.status_code == 200 and undone.json()["reason"] == "Oops"
    assert undone.json()["reversed_at"]


def test_find_and_match_three_invoices(made: dict[str, Any], owner: Client) -> None:
    owed = [invoice(made, price) for price in ("100.00", "200.00", "300.00")]
    stmt = line(made, "678.00", "DEPOSIT")
    found = owner.get(url(made, "find?kinds=invoice")).json()
    assert len(found["invoices"]) == 3 and found["ledger_lines"] == []
    paid = send(
        owner,
        url(made, "match"),
        {
            "statement_lines": [str(stmt.public_id)],
            "invoices": [
                {"invoice": str(i.public_id), "amount": row["open_balance"]}
                for i, row in zip(owed, found["invoices"], strict=True)
            ],
        },
    )
    assert paid.status_code == 201, paid.json()
    assert paid.json()["source"] == "find"


def test_split_and_create_from_line(made: dict[str, Any], owner: Client) -> None:
    received = money(made, "receive", "1000.00")
    stmt = line(made, "990.00", "WIRE NET OF FEE")
    split = send(
        owner,
        url(made, "split"),
        {
            "statement_line": str(stmt.public_id),
            "ledger_lines": [ledger_ref(made, received)],
            "remainder": {"account": str(made["fees"].public_id), "description": "Wire fee"},
        },
    )
    assert split.status_code == 201, split.json()
    assert split.json()["transaction"] == {
        "id": split.json()["transaction"]["id"],
        "kind": "spend",
        "total": "10.00",
    }
    fee = line(made, "-12.00", "MONTHLY FEE")
    created = send(
        owner,
        url(made, "create-from-line"),
        {
            "statement_line": str(fee.public_id),
            "coding": {
                "lines": [{"account": str(made["fees"].public_id), "amount": "12.00"}],
                "tax_mode": "no_tax",
            },
        },
    )
    assert created.status_code == 201, created.json()
    assert created.json()["transaction"]["total"] == "12.00"
    assert created.json()["match"]["source"] == "create"
    moved = send(
        owner,
        url(made, "create-from-line"),
        {
            "statement_line": str(line(made, "-50.00", "TFR").public_id),
            "transfer_account": str(made["savings"].public_id),
        },
    )
    assert moved.status_code == 201 and moved.json()["transfer"]["amount"] == "50.00"


def test_refusal_bodies(made: dict[str, Any], owner: Client) -> None:
    received = money(made, "receive", "990.00")
    stmt = line(made, "1000.00", "DEPOSIT")
    payload = {
        "statement_lines": [str(stmt.public_id)],
        "ledger_lines": [ledger_ref(made, received)],
    }
    off = send(owner, url(made, "match"), payload)
    assert off.status_code == 422
    assert off.json()["code"] == "banking.reconcile.difference"
    assert off.json()["difference"] == "10.00"

    other = line(made, "990.00", "DEPOSIT 2")
    matched = send(
        owner,
        url(made, "match"),
        {"statement_lines": [str(other.public_id)], "ledger_lines": [ledger_ref(made, received)]},
    ).json()
    with org_context(made["org"]):
        LockDate(
            organisation=made["org"], module="bank", level="everyone", date=dt.date(2026, 6, 30)
        ).save()
    adviser = Client()
    adviser.force_login(made["adviser"])
    locked = send(adviser, url(made, "unreconcile"), {"match": matched["id"], "reason": "x"})
    assert locked.status_code == 403
    assert locked.json()["code"] == "banking.reconcile.locked"
    assert "Bank lock date is 2026-06-30" in locked.json()["detail"]

    send(owner, url(made, "settings"), {"enabled": False}, "patch")
    disabled = send(owner, url(made, "match"), payload)
    assert (disabled.status_code, disabled.json()["code"]) == (409, "banking.reconcile.disabled")
    unknown = send(owner, url(made, "match"), {"statement_lines": [str(made["bank"].public_id)]})
    assert unknown.status_code == 400 and "statement_lines" in unknown.json()


def test_permissions_feature_tenancy_schema_and_sweep(
    made: dict[str, Any], owner: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    stmt = line(made, "10.00", "DEPOSIT")
    employee = User.objects.create_user("emp@refined.ca", name="Emp")
    OrganisationMember.objects.create(organisation=made["org"], user=employee, role="employee")
    client = Client()
    client.force_login(employee)
    assert client.get(url(made, "report")).status_code == 403
    assert (
        send(client, url(made, "match"), {"statement_lines": [str(stmt.public_id)]}).status_code
        == 403
    )

    other = Organisation.objects.create(name="Other Ltd.")
    stranger = User.objects.create_user("owner@other.ca", name="Other owner")
    OrganisationMember.objects.create(organisation=other, user=stranger, role="owner")
    foreign = Client()
    foreign.force_login(stranger)
    path = f"/api/v1/o/{other.public_id}/bank-accounts/{made['bank'].public_id}/reconcile/report"
    assert foreign.get(path).status_code == 404

    schema = StringIO()
    call_command("spectacular", "--format", "openapi-json", stdout=schema)
    for suffix in (
        "settings",
        "lines",
        "suggestions",
        "find",
        "match",
        "split",
        "create-from-line",
        "unreconcile",
        "report",
    ):
        assert f"/reconcile/{suffix}" in schema.getvalue()
    call_command("tenant_sweep", stdout=StringIO())
    call_command("permission_check", stdout=StringIO())

    class NoPackage:
        def allows(self, organisation: Organisation | None, key: str) -> bool:
            return key != "accounting.banking.write"

    monkeypatch.setattr(catalogue_drf, "get_resolver", lambda: NoPackage())
    refused = send(owner, url(made, "match"), {"statement_lines": [str(stmt.public_id)]})
    assert (refused.status_code, refused.json()["feature"]) == (402, "accounting.banking.write")
