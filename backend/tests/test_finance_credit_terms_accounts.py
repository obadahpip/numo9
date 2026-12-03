"""FN-04-T11 — credit-terms account mapping (discount received, discount allowed, interest
income, interest expense, penalties): Finance settings fields, ``/finance/credit-terms/accounts``
API, audited.

Acceptance: the mapping is saved and audited (the screen's Playwright check is in
``frontend/e2e/finance-credit-terms.spec.ts``). Also: defaults when nothing is mapped and the
accounts each role accepts; refused accounts (wrong type, a discount account for interest, a
control account, unknown role / id) with nothing saved; back to the default with null; the
postings follow the mapping — the interest run, a not-deductible supplier penalty, an E-07
discount (and the analytics tie-out sees the mapped account); feature finance.credit_terms (402
without the Finance product), permissions view / manage, OpenAPI.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.contacts.models import PaymentTerm
from numo9.contacts.supplier_statements import add_line, create_manual_statement
from numo9.finance.credit_accounts import PENALTY, account_for, save_mapping
from numo9.finance.discount_analytics import discount_analytics
from numo9.finance.interest_run import commit
from numo9.finance.models import FinanceSettings
from numo9.finance.supplier_interest import record_from_statement
from numo9.ledger.models import Account, JournalLine
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve
from numo9.sales.posting import approve as approve_invoice
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.bill_helpers import DAY, bill
from tests.entitlement_helpers import package, subscribe
from tests.finance_helpers import account, chart_org
from tests.journal_helpers import people
from tests.payment_helpers import fund, payment_books
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal


def new_account(org: Any, code: str, name: str, type_: str, subtype: str) -> Account:
    with org_context(org):
        made = Account(
            organisation=org, code=code, name_i18n={"en-ca": name}, type=type_, subtype=subtype
        )
        made.save()
        return made


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    who = people(org)
    client = Client()
    client.force_login(who["owner"])
    return {
        "org": org,
        "who": who,
        "client": client,
        "url": f"/api/v1/o/{org.public_id}/finance/credit-terms/accounts",
    }


def patch(client: Client, url: str, body: dict[str, Any]) -> Any:
    return client.patch(url, body, content_type="application/json")


def by_role(payload: dict[str, Any]) -> dict[str, Any]:
    return {row["role"]: row for row in payload["accounts"]}


def test_defaults_and_choices(ctx: dict[str, Any]) -> None:
    response = ctx["client"].get(ctx["url"])
    assert response.status_code == 200, response.content
    rows = by_role(response.json())
    assert list(rows) == [
        "discount_received",
        "discount_allowed",
        "interest_income",
        "interest_expense",
        "penalty",
    ]
    assert {role: row["account"] for role, row in rows.items()} == dict.fromkeys(rows)
    defaults = {role: (row["default"] or {}).get("code") for role, row in rows.items()}
    assert defaults["interest_income"] == "4500"
    assert defaults["interest_expense"] == defaults["penalty"] == "6050"
    assert defaults["discount_received"] == "5050"
    income_choices = {c["code"] for c in rows["interest_income"]["choices"]}
    assert "4500" in income_choices and "6050" not in income_choices
    expense_choices = {c["code"] for c in rows["interest_expense"]["choices"]}
    assert "5050" not in expense_choices  # a discount account never takes interest
    assert response.json()["last_change"] is None


def test_mapping_saved_and_audited(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    penalties = new_account(org, "6055", "Interest and penalties", "expense", "operating_expense")
    response = patch(ctx["client"], ctx["url"], {"penalty": str(penalties.public_id)})
    assert response.status_code == 200, response.content
    assert by_role(response.json())["penalty"]["account"]["code"] == "6055"
    with org_context(org):
        settings = FinanceSettings.objects.get()
        assert settings.penalty_account_id == penalties.pk
        event = AuditEvent.objects.filter(object_type="finance.FinanceSettings").latest(
            "created_at"
        )
    assert event.changes["penalty_account"][1]["label"] == "6055 · Interest and penalties"
    assert event.actor_user_id == ctx["who"]["owner"].pk
    assert response.json()["last_change"]["by"]
    assert account_for(org, PENALTY) == penalties
    back = patch(ctx["client"], ctx["url"], {"penalty": None})
    assert back.status_code == 200 and by_role(back.json())["penalty"]["account"] is None
    assert account_for(org, PENALTY) == account(org, "6050")


def test_refused_accounts_save_nothing(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    body = {
        "interest_income": str(account(org, "6050").public_id),  # an expense
        "interest_expense": str(account(org, "5050").public_id),  # a discount account
        "penalty": str(account(org, "2100").public_id) if _has(org, "2100") else None,
        "discount_allowed": "00000000-0000-0000-0000-000000000000",
        "rate": "x",
    }
    response = patch(ctx["client"], ctx["url"], body)
    assert response.status_code == 400, response.content
    errors = response.json()["errors"]
    assert {"interest_income", "interest_expense", "discount_allowed", "rate"} <= set(errors)
    assert "type" in errors["interest_income"][0]
    with org_context(org):
        assert not FinanceSettings.objects.exclude(interest_income_account=None).exists()


def _has(org: Any, code: str) -> bool:
    with org_context(org):
        return Account.objects.filter(code=code).exists()


def test_interest_run_posts_to_the_mapped_income_account() -> None:
    books = sales_books()
    books.update(people(books["org"]))
    org = books["org"]
    late_fees = new_account(org, "4590", "Late payment charges", "revenue", "other_income")
    save_mapping(org, {"interest_income": late_fees}, books["owner"])
    with org_context(org):
        term = PaymentTerm.objects.create(
            organisation=org,
            name_i18n={"en-ca": "Net 30, 1.5 % a month"},
            days=30,
            late_interest_pct=D("1.5"),
            late_interest_period="month",
        )
    made = draft(books, [("1", "1000.00", "")])
    with org_context(org):
        made.due_date = dt.date(2026, 10, 16)
        made.terms = term
        made.save(update_fields=["due_date", "terms"])
    approve_invoice(made, books["owner"])
    (invoice,) = commit(org, dt.date(2026, 11, 30), books["owner"]).invoices
    with org_context(org):
        credited = JournalLine.objects.filter(entry=invoice.journal_entry, account=late_fees)
        assert sum(row.credit for row in credited) == D("22.19")


def test_penalty_and_discount_follow_the_mapping() -> None:
    books = payment_books()
    fund(books)
    org = books["org"]
    penalties = new_account(org, "6055", "Interest and penalties", "expense", "operating_expense")
    received = new_account(org, "5055", "Early-payment discounts", "expense", "cost_of_sales")
    save_mapping(org, {"penalty": penalties, "discount_received": received}, books["owner"])
    with org_context(org):
        statement = create_manual_statement(books["supplier"], dt.date(2026, 11, 30))
        line = add_line(statement, dt.date(2026, 11, 20), D("75.00"), reference="PEN-7")
    record = record_from_statement(line, books["owner"], non_deductible=True)
    with org_context(org):
        record.refresh_from_db()
        debits = JournalLine.objects.filter(entry=record.bill.journal_entry, account=penalties)
        assert sum(row.debit for row in debits) == D("75.00")
        term = PaymentTerm.objects.get(code="2_10_net_30")
    paid = approve(
        bill(
            books,
            [("1", "100.00")],
            tax="purchase.ON.standard",
            supplier_invoice_no="CS-1",
            terms=term,
        ),
        books["owner"],
    )
    bill_payments.pay_bill(paid, books["bank"], DAY + dt.timedelta(days=5), D("110.74"))
    with org_context(org):
        assert [
            (row.debit, row.credit) for row in JournalLine.objects.filter(account=received)
        ] == [(D("0.00"), D("2.26"))]  # E-07 posted the discount to the mapped account
    found = discount_analytics(
        org, "purchase", dt.date(2026, 6, 1), dt.date(2026, 6, 30), today=dt.date(2026, 7, 15)
    )
    assert (found.captured, found.gl_discount, found.difference) == (
        D("2.26"),
        D("2.26"),
        D("0.00"),
    )


def test_402_without_the_finance_product(ctx: dict[str, Any]) -> None:
    package("finance", ["accounting", "finance"], "Finance plus")
    subscribe(ctx["org"], package("starter", ["accounting", "tax"], "Starter"))
    for response in (
        ctx["client"].get(ctx["url"]),
        patch(ctx["client"], ctx["url"], {"penalty": None}),
    ):
        assert response.status_code == 402, response.content
        assert response.json()["product"] == "finance"


def test_employee_neither_reads_nor_changes(ctx: dict[str, Any]) -> None:
    clerk = User.objects.create_user("lee@maple.ca", name="Lee")
    OrganisationMember.objects.create(organisation=ctx["org"], user=clerk, role="employee")
    client = Client()
    client.force_login(clerk)
    assert client.get(ctx["url"]).status_code == 403
    assert patch(client, ctx["url"], {"penalty": None}).status_code == 403


def test_in_openapi_schema(ctx: dict[str, Any]) -> None:
    paths = ctx["client"].get("/api/schema/", {"format": "json"}).json()["paths"]
    assert "/api/v1/o/{org}/finance/credit-terms/accounts" in paths
