"""N-08-T11 — T5 worksheet: dividends / interest from flagged ledger accounts + manual recipients
(SIN / BN encrypted, recipient type).

Acceptance (integration, through the API): the worksheet lists the payments — the year's debit
lines of posted journals on flagged accounts, matched to recipients by contact, plus manual
payments. Also: refresh is idempotent and drops reversed journals, SIN / BN stored encrypted and
answered masked only, validation codes, problems (no recipient, no SIN / BN), ledger payments
can't be re-valued or deleted, a recipient in use can't be deleted, roles, tenant sweep, OpenAPI.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.test import Client

from numo9.accounts.models import User
from numo9.ledger.models import Account, JournalType
from numo9.ledger.services import post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from numo9.tenancy.sweep import run_sweep
from numo9.yearend.models import T5Recipient, YearendError
from tests.payment_helpers import payment_books
from tests.people_helpers import SIN_A

pytestmark = pytest.mark.django_db
D = Decimal


def post(c: Client, url: str, body: Any = None) -> Any:
    return c.post(url, body or {}, content_type="application/json")


def patch(c: Client, url: str, body: Any) -> Any:
    return c.patch(url, body, content_type="application/json")


def journal(books: dict[str, Any], day: dt.date, debit: Account, amount: str, contact: Any) -> Any:
    with org_context(books["org"]):
        return post_journal(
            JournalSpec(
                date=day,
                type=JournalType.MANUAL,
                narration="Dividend paid",
                lines=[
                    LineSpec(debit, debit=D(amount), contact=contact),
                    LineSpec(books["bank"].gl_account, credit=D(amount)),
                ],
            ),
            organisation=books["org"],
            user=books["owner"],
            override_reason="Test fixture: cash not modelled here.",
        )


@pytest.fixture
def ctx() -> dict[str, Any]:
    books = payment_books()
    org = books["org"]
    with org_context(org):
        equity = Account.objects.filter(type="equity", system_role="").order_by("code")
        books["dividends"] = equity.first()
        books["interest"] = (
            Account.objects.filter(type="expense", deleted_at__isnull=True)
            .exclude(pk=books["expense"].pk)
            .order_by("-code")
            .first()
        )
    client = Client()
    client.force_login(books["owner"])
    books["client"] = client
    books["base"] = f"/api/v1/o/{org.public_id}/payroll/year-end"
    return books


def test_worksheet_lists_ledger_and_manual_payments(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    # flag the accounts
    r = post(
        c,
        f"{base}/t5/accounts",
        {"account": str(ctx["dividends"].public_id), "kind": "eligible_dividend"},
    )
    assert r.status_code == 201, r.json()
    assert (
        post(
            c,
            f"{base}/t5/accounts",
            {"account": str(ctx["interest"].public_id), "kind": "interest"},
        ).status_code
        == 201
    )
    dup = post(
        c, f"{base}/t5/accounts", {"account": str(ctx["interest"].public_id), "kind": "interest"}
    )
    assert dup.status_code == 400
    # recipients: Maya (individual, SIN) is the "supplier" contact; Northern Holdings (corp, no BN)
    maya = post(
        c,
        f"{base}/t5/recipients",
        {
            "recipient_type": "1",
            "last_name": "Chen",
            "first_name": "Maya",
            "sin": "046 454 286",
            "contact": str(ctx["supplier"].public_id),
            "city": "Toronto",
            "province": "ON",
        },
    )
    assert maya.status_code == 201, maya.json()
    body = maya.json()
    assert body["identifier"] == "*** *** 286" and "sin" not in body and SIN_A not in str(body)
    northern = post(
        c,
        f"{base}/t5/recipients",
        {"recipient_type": "3", "business_name": "Northern Holdings Inc."},
    ).json()
    # journals: an eligible dividend to Maya, interest (no contact), a 2025 one, a reversed one
    journal(ctx, dt.date(2026, 3, 31), ctx["dividends"], "5000.00", ctx["supplier"])
    journal(ctx, dt.date(2026, 12, 15), ctx["interest"], "420.00", None)
    journal(ctx, dt.date(2025, 12, 31), ctx["dividends"], "999.00", ctx["supplier"])
    gone = journal(ctx, dt.date(2026, 6, 30), ctx["dividends"], "100.00", ctx["supplier"])
    refreshed = post(c, f"{base}/2026/t5/worksheet/refresh").json()
    assert refreshed["refreshed"] == {"added": 3, "removed": 0, "matched": 2}
    from numo9.ledger.services import reverse

    with org_context(ctx["org"]):
        reverse(gone, user=ctx["owner"], date=dt.date(2026, 7, 2))
    again = post(c, f"{base}/2026/t5/worksheet/refresh").json()
    assert again["refreshed"] == {"added": 0, "removed": 1, "matched": 0}
    # a manual interest payment to Northern Holdings
    manual = post(
        c,
        f"{base}/2026/t5/payments",
        {
            "date": "2026-11-30",
            "kind": "interest",
            "amount": "80.00",
            "recipient": northern["id"],
            "description": "Loan interest",
        },
    )
    assert manual.status_code == 201, manual.json()
    sheet = c.get(f"{base}/2026/t5/worksheet").json()
    rows = sheet["payments"]
    assert [(p["date"], p["kind"], p["amount"], p["source"]) for p in rows] == [
        ("2026-03-31", "eligible_dividend", "5000.00", "ledger"),
        ("2026-11-30", "interest", "80.00", "manual"),
        ("2026-12-15", "interest", "420.00", "ledger"),
    ]
    assert rows[0]["recipient"]["name"] == "Chen, Maya" and rows[0]["journal"]["number"]
    assert rows[2]["recipient"] is None
    assert sheet["totals"] == {"eligible_dividend": "5000.00", "interest": "500.00"}
    assert {p["code"] for p in sheet["problems"]} == {
        "yearend.t5.no_recipient",
        "yearend.t5.no_identifier",
    }
    # choose the recipient of the interest line; a ledger payment can't be re-valued or deleted
    url = f"{base}/2026/t5/payments/{rows[2]['id']}"
    assert patch(c, url, {"amount": "1.00"}).status_code == 400
    assert c.delete(url).status_code == 409
    assert patch(c, url, {"recipient": northern["id"]}).status_code == 200
    # Northern gets its BN: no problem left
    assert (
        patch(c, f"{base}/t5/recipients/{northern['id']}", {"bn": "123456782"}).json()["identifier"]
        == "****** 782"
    )
    final = c.get(f"{base}/2026/t5/worksheet").json()
    assert final["problems"] == []
    assert {r["recipient"]["name"]: r["totals"] for r in final["recipients"]} == {
        "Chen, Maya": {"eligible_dividend": "5000.00"},
        "Northern Holdings Inc.": {"interest": "500.00"},
    }
    # in use: can't delete
    assert c.delete(f"{base}/t5/recipients/{northern['id']}").status_code == 409
    # SIN stored encrypted
    with connection.cursor() as cursor:
        cursor.execute("SELECT sin FROM yearend_t5recipient WHERE last_name = 'Chen'")
        stored = cursor.fetchone()[0]
    assert stored and SIN_A not in stored


@pytest.mark.parametrize(
    ("values", "field", "code"),
    [
        ({"recipient_type": "9", "last_name": "X"}, "recipient_type", "yearend.t5_recipient.type"),
        ({"recipient_type": "1"}, "last_name", "yearend.t5_recipient.name"),
        ({"recipient_type": "3"}, "business_name", "yearend.t5_recipient.name"),
        (
            {"recipient_type": "1", "last_name": "X", "sin": "046454287"},
            "sin",
            "yearend.t5_recipient.sin",
        ),
        (
            {"recipient_type": "3", "business_name": "X", "bn": "123456789"},
            "bn",
            "yearend.t5_recipient.bn",
        ),
    ],
)
def test_recipient_validation(
    ctx: dict[str, Any], values: dict[str, str], field: str, code: str
) -> None:
    with org_context(ctx["org"]), pytest.raises(YearendError) as error:
        T5Recipient(organisation=ctx["org"], **values).save()
    assert error.value.error_dict[field][0].code == code


def test_joint_account_and_bn15(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        joint = T5Recipient(
            organisation=ctx["org"],
            recipient_type="2",
            last_name="Nair",
            first_name="Priya",
            second_holder="Arun Nair",
            sin="046454286",
        )
        joint.save()
        assert (
            joint.display_name == "Nair, Priya & Arun Nair"
            and joint.identifier_masked == "*** *** 286"
        )
        corp = T5Recipient(
            organisation=ctx["org"],
            recipient_type="3",
            business_name="Pine Ltd",
            bn="123456782 RZ 0001",
            sin="046454286",
        )
        corp.save()
        assert (
            corp.bn == "123456782RZ0001"
            and corp.sin == ""
            and corp.identifier_masked == "****** 782"
        )


def test_manual_payment_validation_and_roles(ctx: dict[str, Any]) -> None:
    c, base = ctx["client"], ctx["base"]
    bad = post(
        c, f"{base}/2026/t5/payments", {"date": "2025-12-31", "kind": "interest", "amount": "5"}
    )
    assert bad.status_code == 400 and "date" in bad.json()["errors"]
    neg = post(
        c, f"{base}/2026/t5/payments", {"date": "2026-01-31", "kind": "interest", "amount": "0"}
    )
    assert neg.status_code == 400 and "amount" in neg.json()["errors"]
    employee = User.objects.create_user("emp@x.ca", name="Emp")
    OrganisationMember.objects.create(organisation=ctx["org"], user=employee, role="employee")
    c.force_login(employee)
    assert c.get(f"{base}/2026/t5/worksheet").status_code == 403
    assert c.get(f"{base}/t5/recipients").status_code == 403


def test_openapi_and_tenant_sweep(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    for route in (
        "t5/accounts",
        "t5/recipients/{public_id}",
        "{year}/t5/worksheet",
        "{year}/t5/worksheet/refresh",
        "{year}/t5/payments/{public_id}",
    ):
        assert f"/api/v1/o/{{org}}/payroll/year-end/{route}" in paths, route
    results = run_sweep(urlconf="tests.yearend_sweep_urls")
    assert len(results) >= 9
    assert [r.problems for r in results if not r.ok] == []
