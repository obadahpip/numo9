"""FN-04-T07 — the interest run: preview → interest-charge invoices.

Acceptance (integration): a run creates **one invoice per customer** (and currency), posted Dr
AR / Cr the configured interest income account, with the exempt tax code (no tax line). Also: the
preview writes nothing and lists the skipped invoices with the reason; the days charged are
recorded so a second run charges nothing and a later run starts where this one ended; the
interest invoice never earns interest; a stale preview total is refused; drafts on request; the
periodic job charges organisations with the automatic run on, on the 1st of their month, once;
the management command previews and commits.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from io import StringIO
from typing import Any

import pytest
from django.core.management import call_command

from numo9.contacts.models import PaymentTerm
from numo9.finance.credit_accounts import CreditTermsRefused
from numo9.finance.credit_interest import SKIP_DISPUTED, SKIP_GRACE, overdue_interest
from numo9.finance.interest_run import commit, preview, run_due
from numo9.finance.models import FinanceSettings
from numo9.ledger.models import Account, JournalLine
from numo9.sales.models import Invoice, LateFeeCharge
from numo9.sales.posting import approve
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal
DUE = dt.date(2026, 10, 16)
AS_AT = dt.date(2026, 11, 30)  # 45 days after DUE


@pytest.fixture
def books() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    with org_context(books["org"]):
        books["term"] = PaymentTerm.objects.create(
            organisation=books["org"],
            name_i18n={"en-ca": "Net 30, 1.5 % a month"},
            days=30,
            late_interest_pct=D("1.5"),
            late_interest_period="month",
            late_interest_grace_days=15,
            late_interest_minimum=D("5.00"),
        )
        books["income"] = Account.objects.get(code="4500")  # the template's Interest income
    return books


def invoice(books: dict[str, Any], price: str, due: dt.date, province: str = "ON") -> Invoice:
    made = draft(books, [("1", price, "")], province=province)
    with org_context(books["org"]):
        made.due_date = due
        made.terms = books["term"]
        made.save(update_fields=["due_date", "terms"])
    return approve(made, books["owner"])


@pytest.fixture
def overdue(books: dict[str, Any]) -> dict[str, Invoice]:
    made = {
        "on_1": invoice(books, "1000.00", DUE),  # 22.19
        "on_2": invoice(books, "80.00", dt.date(2026, 11, 13)),  # 17 days: 0.67 → minimum 5.00
        "bc": invoice(books, "2000.00", DUE, province="BC"),  # 44.38
        "disputed": invoice(books, "3390.00", DUE, province="QC"),
        "recent": invoice(books, "450.00", dt.date(2026, 11, 22)),  # within grace
    }
    with org_context(books["org"]):
        Invoice.objects.filter(pk=made["disputed"].pk).update(disputed=True)
    return made


def test_preview_groups_per_customer_and_writes_nothing(
    books: dict[str, Any], overdue: dict[str, Invoice]
) -> None:
    shown = preview(books["org"], AS_AT)
    totals = {charge.contact_name: (charge.total, len(charge.lines)) for charge in shown.charges}
    assert totals == {"BC Customer Ltd": (D("44.38"), 1), "ON Customer Ltd": (D("27.19"), 2)}
    assert shown.total == D("71.57")
    assert {line.number: line.skipped for line in shown.skipped} == {
        overdue["disputed"].number: SKIP_DISPUTED,
        overdue["recent"].number: SKIP_GRACE,
    }
    assert shown.account == books["income"] and shown.tax_code == "sales.exempt"
    with org_context(books["org"]):
        assert not LateFeeCharge.objects.exists()
        assert Invoice.objects.count() == 5


def test_run_creates_one_posted_invoice_per_customer(
    books: dict[str, Any], overdue: dict[str, Invoice]
) -> None:
    org = books["org"]
    result = commit(org, AS_AT, books["owner"], expected_total=D("71.57"))
    assert len(result.invoices) == 2 and result.total == D("71.57")
    with org_context(org):
        made = {inv.contact.display_name: inv for inv in result.invoices}
        on = made["ON Customer Ltd"]
        assert (on.status, on.date, on.due_date, on.total, on.tax_total) == (
            "approved",
            AS_AT,
            AS_AT,
            D("27.19"),
            D("0.00"),
        )
        lines = list(on.lines.order_by("position"))
        assert [(line.unit_price, line.account_id, line.tax_code.code) for line in lines] == [
            (D("22.19"), books["income"].pk, "sales.exempt"),
            (D("5.00"), books["income"].pk, "sales.exempt"),
        ]
        assert lines[0].description.startswith(f"Interest on {overdue['on_1'].number}: ")
        assert "45 days at 1.5 % per month on 1,000.00" in lines[0].description
        # Dr AR / Cr interest income, nothing else (exempt: no tax line)
        posted: dict[str, Decimal] = {}
        for row in JournalLine.objects.filter(entry=on.journal_entry).select_related("account"):
            key = row.account.system_role or row.account.code
            posted[key] = posted.get(key, D("0")) + row.debit - row.credit
        assert posted == {"ar": D("27.19"), "4500": D("-27.19")}
        charges = LateFeeCharge.objects.filter(fee_invoice=on)
        assert sorted((c.start, c.end, c.days, c.amount) for c in charges) == [
            (DUE, AS_AT, 45, D("22.19")),
            (dt.date(2026, 11, 13), AS_AT, 17, D("5.00")),
        ]
    # a second run the same day charges nothing; the interest invoices never earn interest
    assert commit(org, AS_AT).invoices == []
    later = {line.number: line for line in overdue_interest(org, dt.date(2026, 12, 31))}
    assert later[overdue["on_1"].number].calculation.start == AS_AT  # type: ignore[union-attr]
    assert not {inv.number for inv in result.invoices} & set(later)


def test_stale_preview_and_drafts(books: dict[str, Any], overdue: dict[str, Invoice]) -> None:
    org = books["org"]
    with pytest.raises(CreditTermsRefused) as refused:
        commit(org, AS_AT, books["owner"], expected_total=D("70.00"))
    assert refused.value.code == "finance.interest_run.stale"
    result = commit(org, AS_AT, books["owner"], drafts=True)
    assert {inv.status for inv in result.invoices} == {"draft"}
    with org_context(org):
        assert all(inv.journal_entry_id is None for inv in result.invoices)


def test_the_periodic_job_runs_on_the_first_once(
    books: dict[str, Any], overdue: dict[str, Invoice]
) -> None:
    org = books["org"]
    december_1 = dt.datetime(2026, 12, 1, 15, 0, tzinfo=dt.UTC)  # 10:00 in Toronto
    assert run_due(december_1)["invoices"] == 0  # the automatic run is off by default
    with org_context(org):
        FinanceSettings.objects.create(organisation=org, auto_interest_run=True)
    assert run_due(december_1 - dt.timedelta(days=1))["invoices"] == 0  # not the 1st
    assert run_due(december_1) == {"organisations": 1, "invoices": 2, "failed": 0}
    with org_context(org):
        assert set(LateFeeCharge.objects.values_list("end", flat=True)) == {AS_AT}
    assert run_due(december_1 + dt.timedelta(hours=1))["invoices"] == 0  # idempotent


def test_management_command_previews_then_commits(
    books: dict[str, Any], overdue: dict[str, Invoice]
) -> None:
    out = StringIO()
    org_id = str(books["org"].public_id)
    call_command("interest_run", org=org_id, as_at="2026-11-30", stdout=out)
    assert "total 71.57 in 2 invoice(s)" in out.getvalue()
    assert f"skipped {overdue['disputed'].number}: disputed" in out.getvalue()
    with org_context(books["org"]):
        assert not LateFeeCharge.objects.exists()
    out = StringIO()
    call_command("interest_run", org=org_id, as_at="2026-11-30", commit=True, stdout=out)
    assert "created 2 invoice(s), 71.57" in out.getvalue()
