"""R-02-T12 — FX fixture suite: tests/fixtures/compliance/fx_2026.yaml.

Every scenario — document conversion (with HST, with line-sum rounding), payments at other rates
(in full, partial at two rates, overpaid), a cross-currency payment, a credit note at another
rate, a revaluation and its automatic reversal, a revision after a partial payment, a USD bill
paid at a lower rate — is posted through the real services on fresh books (Ontario, USD turned
on, the fixture's Bank of Canada rates), then the balances it names are compared to the cent:
AR / AP / bank / exchange clearing (CAD and USD), the FX gain or loss account, HST payable,
sales, rounding. Each scenario also leaves the receivables check (``ledger_check``) and the trial
balance whole. Acceptance: 100 % pass.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from django.db.models import Sum

from numo9.banking.fx import clearing_account
from numo9.banking.services import create_bank_account
from numo9.currencies.revaluation import post_revaluation
from numo9.ledger.models import Account, JournalLine
from numo9.ledger.reversals import post_due_reversals
from numo9.sales.ledger_check import check_ar_control, check_trial_balance
from numo9.sales.models import Invoice, InvoiceLine
from numo9.sales.posting import approve, recalculate
from numo9.sales.receipts import receive_payment
from numo9.tax.resolver import code_for
from numo9.tenancy.context import org_context
from tests.fx_helpers import DAY, fx_books, rate

pytestmark = [pytest.mark.django_db, pytest.mark.compliance]

FIXTURE = Path(__file__).parent / "fixtures" / "compliance" / "fx_2026.yaml"
DOCUMENT: dict[str, Any] = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
D = Decimal


def _day(value: str | None) -> dt.date:
    return dt.date.fromisoformat(value) if value else DAY


class Run:
    def __init__(self) -> None:
        for day, value in DOCUMENT["rates"].items():
            rate(dt.date.fromisoformat(day), value)
        self.books = fx_books()
        self.org = self.books["org"]
        self.owner = self.books["owner"]
        self.usd = create_bank_account(
            self.org, type="chequing", display_name="USD", currency="USD"
        )
        self.invoices: list[Invoice] = []
        self.bills: list[Any] = []

    # ---- steps ----------------------------------------------------------------------------

    def invoice(self, step: dict[str, Any]) -> None:
        org, day = self.org, _day(step.get("date"))
        prices = step.get("lines") or [step["price"]]
        tax = step.get("tax", "")
        with org_context(org):
            made = Invoice(
                organisation=org,
                contact=self.books["customer"],
                date=day,
                currency="USD",
                tax_mode="exclusive" if tax else "no_tax",
                **({"exchange_rate": D(step["rate"])} if step.get("rate") else {}),
            )
            made.save()
            for position, price in enumerate(prices):
                InvoiceLine(
                    organisation=org,
                    document=made,
                    position=position,
                    description=f"Line {position + 1}",
                    quantity=D(step.get("qty", "1")),
                    unit_price=D(price),
                    account=self.books["revenue"],
                    tax_code=code_for(tax, "sales", day, org) if tax else None,
                ).save()
            recalculate(made)
        self.invoices.append(approve(made, self.owner))

    def pay(self, step: dict[str, Any]) -> None:
        target = self.invoices[step["invoice"]]
        cad = step.get("bank") == "cad"
        receive_payment(
            self.books["customer"],
            self.books["bank"] if cad else self.usd,
            _day(step.get("date")),
            D(step["amount"]),
            self.owner,
            allocations=[(target, D(step.get("allocate", step["amount"])))],
            currency="USD" if cad else "",
            bank_amount=D(step["bank_amount"]) if step.get("bank_amount") else None,
        )

    def credit_note(self, step: dict[str, Any]) -> None:
        from numo9.sales.credit_notes import apply_credit_note
        from numo9.sales.credit_notes import approve as approve_note
        from tests.credit_note_helpers import credit_note

        day = _day(step.get("date"))
        note = approve_note(
            credit_note(
                self.books,
                [("1", step["price"], "")],
                currency="USD",
                contact=self.books["customer"],
                date=day,
                tax_mode="no_tax",
            ),
            self.owner,
        )
        target = self.invoices[step["apply_to"]]
        apply_credit_note(note, [(target, D(step["price"]))], self.owner, date=day)

    def revalue(self, step: dict[str, Any]) -> None:
        post_revaluation(self.org, _day(step["date"]), self.owner)

    def reverse_due(self, step: dict[str, Any]) -> None:
        day = _day(step["date"])
        post_due_reversals(dt.datetime(day.year, day.month, day.day, 16, 0, tzinfo=dt.UTC))

    def revise(self, step: dict[str, Any]) -> None:
        from numo9.sales.revise import revise
        from numo9.sales.revisions import build_revision

        target = self.invoices[step["invoice"]]
        with org_context(self.org):
            opened = build_revision(Invoice._base_manager.get(pk=target.pk))
        opened.lines[0]["quantity"] = D(step["qty"])
        opened.reason = "Fixture"
        revise(target, opened, self.owner)

    def bill(self, step: dict[str, Any]) -> None:
        from numo9.orgsettings.models import TaxRegistration
        from numo9.purchases.bill_posting import approve as approve_bill
        from numo9.purchases.bills import recalculate as recalculate_bill
        from numo9.purchases.models import Bill, BillLine
        from numo9.rbac.models import ApprovalLimit
        from tests.contact_helpers import contact

        org, day = self.org, _day(step.get("date"))
        tax = step.get("tax", "")
        with org_context(org):
            if not TaxRegistration.objects.exists():
                TaxRegistration(
                    organisation=org,
                    type="rt",
                    number="123456782RT0001",
                    effective_from=dt.date(2020, 1, 1),
                ).save()
                ApprovalLimit.objects.create(
                    user=self.owner, doc_type="bill", max_amount=D("100000")
                )
            supplier = contact(org, f"Supplier {len(self.bills)}", roles=["supplier"])
            made = Bill(
                organisation=org,
                contact=supplier,
                date=day,
                due_date=day + dt.timedelta(days=30),
                currency="USD",
                supplier_invoice_no=f"F-{len(self.bills)}",
                tax_mode="exclusive" if tax else "no_tax",
            )
            made.save()
            BillLine(
                organisation=org,
                document=made,
                description="Goods",
                quantity=D("1"),
                unit_price=D(step["price"]),
                account=Account.objects.filter(subtype="operating_expense").order_by("code")[0],
                tax_code=code_for(tax, "purchase", day, org) if tax else None,
            ).save()
            recalculate_bill(made)
        self.bills.append(approve_bill(made, self.owner))

    def pay_bill(self, step: dict[str, Any]) -> None:
        from numo9.purchases.bill_payments import pay_bill
        from tests.payment_helpers import fund

        fund({**self.books, "bank": self.usd}, "10000.00")
        pay_bill(
            self.bills[step["bill"]],
            self.usd,
            _day(step.get("date")),
            D(step["amount"]),
            self.owner,
        )

    def check(self, step: dict[str, Any]) -> None:
        self.assert_expect(step["expect"])

    # ---- balances -------------------------------------------------------------------------

    def balance(self, **where: Any) -> tuple[Decimal, Decimal]:
        with org_context(self.org):
            totals = JournalLine.objects.filter(**where).aggregate(
                debit=Sum("debit"), credit=Sum("credit"), foreign=Sum("foreign_amount")
            )
        return (
            D(totals["debit"] or 0) - D(totals["credit"] or 0),
            D(totals["foreign"] or 0),
        )

    def assert_expect(self, expect: dict[str, Any]) -> None:
        pairs: dict[str, dict[str, Any]] = {
            "ar": {"account__system_role": "ar"},
            "ap": {"account__system_role": "ap"},
            "bank": {"account": self.usd.gl_account},
        }
        for key, where in pairs.items():
            if key in expect:
                assert self.balance(**where) == tuple(D(v) for v in expect[key]), key
        if "clearing" in expect:
            account = clearing_account(self.org, "USD").gl_account
            assert self.balance(account=account) == tuple(D(v) for v in expect["clearing"])
        singles: dict[str, dict[str, Any]] = {
            "fx": {"account__system_role": "fx_gain_loss"},
            "hst": {"account__system_role": "gst_hst_payable"},
            "sales": {"account": self.books["revenue"]},
            "rounding": {"account__system_role": "rounding"},
        }
        for key, where in singles.items():
            if key in expect:
                assert self.balance(**where)[0] == D(expect[key]), key


def test_fixture_covers_the_r02_edge_cases() -> None:
    names = {s["name"] for s in DOCUMENT["scenarios"]}
    for needed in ("partial", "cross_currency", "revision", "rounding", "revaluation", "bill"):
        assert any(needed in name for name in names), needed


@pytest.mark.parametrize(
    "scenario", DOCUMENT["scenarios"], ids=[s["name"] for s in DOCUMENT["scenarios"]]
)
def test_scenario_to_the_cent(scenario: dict[str, Any]) -> None:
    run = Run()
    for step in scenario["steps"]:
        getattr(run, step["do"])(step)
    run.assert_expect(scenario["expect"])
    assert check_ar_control(run.org) == []
    assert check_trial_balance(run.org) == []
