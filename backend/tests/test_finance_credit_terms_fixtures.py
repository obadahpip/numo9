"""FN-04-T16 — credit-terms fixture set and acceptance tests.

``tests/fixtures/finance/credit_terms/*.yaml`` (the client-formula placeholder of FN-04-T17 is
read by its own test) — each scenario runs on fresh books through the real services:

- ``late_interest.yaml`` — invoices approved (payments received, disputes), the interest run
  committed: the interest per invoice, the skipped ones, and the journal **Dr AR / Cr the
  configured interest income account** (default or mapped), no tax line;
- ``supplier_interest.yaml`` — bills approved, supplier interest accrued: Dr the configured
  **interest expense / penalty** account / Cr AP;
- ``discounts.yaml`` — bills paid inside / after the window: E-07's discount posted once to the
  configured **discount received** account (default or mapped), and the analytics (captured,
  missed, share, GL tie-out difference 0.00);
- ``cost_of_forgoing.yaml`` — the bill's pay now or later figures, and the annual cost equals the
  formula (d ÷ (1 − d)) × (365 ÷ (N − D)) computed here independently and the hand-worked figure.

Deliverable acceptance (Project_Phases.md): late interest and discounts post to configured
accounts; cost-of-forgoing figure matches formula. The YAML files carry their review status
(accountant sign-off pending with the pull request).
"""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from numo9.contacts.models import PaymentTerm
from numo9.finance.cost_of_forgoing import for_bill
from numo9.finance.credit_accounts import save_mapping
from numo9.finance.discount_analytics import discount_analytics
from numo9.finance.interest_run import commit, preview
from numo9.finance.supplier_interest import accrue
from numo9.ledger.models import Account, JournalLine
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.purchases.models import Bill
from numo9.sales.models import Invoice
from numo9.sales.posting import approve as approve_invoice
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY, bill
from tests.journal_helpers import people
from tests.payment_helpers import fund, payment_books
from tests.sales_helpers import draft, sales_books

pytestmark = pytest.mark.django_db
D = Decimal
FIXTURES = Path(__file__).parent / "fixtures" / "finance" / "credit_terms"
FILES = {"late_interest": 3, "supplier_interest": 2, "discounts": 2, "cost_of_forgoing": 6}


def _load(name: str) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load((FIXTURES / f"{name}.yaml").read_text())
    return data


def _params(name: str, key: str = "scenarios") -> list[Any]:
    return [pytest.param(item, id=str(item["name"]).split(" ")[0]) for item in _load(name)[key]]


def test_fixture_set_has_the_planned_scenarios() -> None:
    for name, count in FILES.items():
        data = _load(name)
        items = data["scenarios"] if "scenarios" in data else data["cases"]
        assert len(items) == count, name
        assert str(data["review"]).startswith("pending")


def _account(org: Any, spec: dict[str, str]) -> Account:
    with org_context(org):
        made = Account(
            organisation=org,
            code=spec["code"],
            name_i18n={"en-ca": spec["name"]},
            type=spec["type"],
            subtype=spec["subtype"],
        )
        made.save()
        return made


def _journal(org: Any, entries: list[Any]) -> dict[str, dict[str, Decimal]]:
    """Per account (code, or AR / AP for the control accounts): debit and credit totals."""
    out: dict[str, dict[str, Decimal]] = {}
    with org_context(org):
        for line in JournalLine.objects.filter(entry__in=entries).select_related("account"):
            role = line.account.system_role
            key = {"ar": "AR", "ap": "AP"}.get(role, line.account.code)
            row = out.setdefault(key, {"debit": D("0.00"), "credit": D("0.00")})
            row["debit"] += line.debit
            row["credit"] += line.credit
    return out


def _check_journal(found: dict[str, dict[str, Decimal]], expected: dict[str, Any]) -> None:
    assert set(found) == set(expected), found
    for key, sides in expected.items():
        for side, amount in sides.items():
            assert found[key][side] == D(amount), (key, side, found[key])


# ---- late interest ---------------------------------------------------------------------------


@pytest.mark.parametrize("scenario", _params("late_interest"))
def test_late_interest_posts_to_the_configured_account(scenario: dict[str, Any]) -> None:
    from numo9.banking.services import create_bank_account
    from numo9.sales.receipts import receive_payment

    books = sales_books()
    books.update(people(books["org"]))
    org = books["org"]
    if scenario["income"] != "default":
        save_mapping(org, {"interest_income": _account(org, scenario["income"])}, books["owner"])
    spec = scenario["term"]
    with org_context(org):
        term = PaymentTerm.objects.create(
            organisation=org,
            name_i18n={"en-ca": f"Fixture {scenario['name'][:2]}"},
            days=30,
            late_interest_pct=D(spec["rate"]),
            late_interest_period=spec["period"],
            late_interest_grace_days=spec["grace"],
            late_interest_minimum=D(spec["minimum"]),
        )
    bank = create_bank_account(org, type="chequing", display_name="TD Chequing")
    numbers: dict[str, str] = {}
    for item in scenario["invoices"]:
        made = draft(books, [("1", item["amount"], "")], date=dt.date(2026, 9, 1))
        with org_context(org):
            made.due_date = item["due"]
            made.terms = term
            made.save(update_fields=["due_date", "terms"])
        invoice = approve_invoice(made, books["owner"])
        numbers[item["ref"]] = invoice.number
        if item.get("disputed"):
            with org_context(org):
                Invoice.objects.filter(pk=invoice.pk).update(disputed=True)
        for payment in item.get("payments", []):
            receive_payment(
                invoice.contact, bank, payment["day"], D(payment["amount"]), books["owner"]
            )
    as_at = scenario["as_at"]
    shown = preview(org, as_at)
    lines = {line.number: line.amount for c in shown.charges for line in c.lines}
    expect = scenario["expect"]
    assert lines == {numbers[ref]: D(v) for ref, v in expect["lines"].items()}
    skipped = {line.number: line.skipped for line in shown.skipped}
    assert skipped == {numbers[ref]: why for ref, why in expect.get("skipped", {}).items()}
    result = commit(org, as_at, books["owner"], expected_total=D(expect["total"]))
    assert result.total == D(expect["total"])
    with org_context(org):
        entries = [Invoice.objects.get(pk=i.pk).journal_entry for i in result.invoices]
        assert all(i.tax_total == 0 for i in result.invoices)
    _check_journal(_journal(org, entries), expect["journal"])


# ---- supplier interest -----------------------------------------------------------------------


@pytest.mark.parametrize("scenario", _params("supplier_interest"))
def test_supplier_interest_posts_to_the_configured_account(scenario: dict[str, Any]) -> None:
    books = payment_books()
    org = books["org"]
    mapping = {role: _account(org, spec) for role, spec in scenario["accounts"].items()}
    if mapping:
        save_mapping(org, mapping, books["owner"])
    with org_context(org):
        term = PaymentTerm.objects.get(code="2_10_net_30")
        term.late_interest_pct = D(scenario["term"]["rate"])
        term.late_interest_period = scenario["term"]["period"]
        term.save()
    for position, item in enumerate(scenario["bills"]):
        approve_bill(
            bill(
                books,
                [("1", item["amount"])],
                supplier_invoice_no=f"FX-{item['ref']}-{position}",
                terms=term,
            ),
            books["owner"],
        )
    made = accrue(org, scenario["as_at"], books["owner"], non_deductible=scenario["non_deductible"])
    expect = scenario["expect"]
    assert sum((r.amount for r in made), D("0.00")) == D(expect["total"])
    assert {r.non_deductible for r in made} == {scenario["non_deductible"]}
    with org_context(org):
        entries = list(
            {Bill.objects.get(pk=r.bill_id).journal_entry for r in made}  # posted after create
        )
    assert len(entries) == 1  # one bill per supplier and currency
    _check_journal(_journal(org, entries), expect["journal"])


# ---- discounts -------------------------------------------------------------------------------


@pytest.mark.parametrize("scenario", _params("discounts"))
def test_discounts_post_to_the_configured_account(scenario: dict[str, Any]) -> None:
    books = payment_books()
    fund(books)
    org = books["org"]
    mapping = {role: _account(org, spec) for role, spec in scenario["accounts"].items()}
    if mapping:
        save_mapping(org, mapping, books["owner"])
    with org_context(org):
        term = PaymentTerm.objects.get(code="2_10_net_30")
    payments = []
    for item in scenario["bills"]:
        made = approve_bill(
            bill(
                books,
                [("1", "1000.00")],
                tax="purchase.ON.standard",
                supplier_invoice_no=f"FX-{item['ref']}",
                terms=term,
            ),
            books["owner"],
        )
        paid = item["paid"]
        payments.append(bill_payments.pay_bill(made, books["bank"], paid["day"], D(paid["amount"])))
    expect = scenario["expect"]
    with org_context(org):
        target = Account.objects.get(code=expect["discount_account"])
        credited = JournalLine.objects.filter(account=target)
        assert sum((row.credit - row.debit for row in credited), D("0.00")) == D(
            expect["journal_credit"]
        )
        # Posted once, by the payment (E-07): only payment journals touch the account.
        assert {row.entry_id for row in credited} <= {p.journal_entry_id for p in payments}
    found = discount_analytics(
        org, "purchase", dt.date(2026, 6, 1), dt.date(2026, 6, 30), today=dt.date(2026, 7, 15)
    )
    assert found.captured == D(expect["captured"])
    assert found.missed == D(expect["missed"])
    assert found.difference == D(expect["difference"])
    if "share" in expect:
        assert found.as_dict()["share"] == expect["share"]


# ---- cost of forgoing ------------------------------------------------------------------------


def _formula(pct: Decimal, net: int, window: int) -> Decimal:
    """(d ÷ (1 − d)) × (365 ÷ (N − D)) in percent, 2 decimals — computed here, not by the app."""
    d = pct / 100
    value = (d / (1 - d)) * (D(365) / D(net - window)) * 100
    return value.quantize(D("0.01"), rounding=ROUND_HALF_UP)


@pytest.mark.parametrize("case", _params("cost_of_forgoing", "cases"))
def test_cost_of_forgoing_matches_the_formula(case: dict[str, Any]) -> None:
    books = payment_books()
    org = books["org"]
    with org_context(org):
        term = PaymentTerm.objects.create(
            organisation=org,
            name_i18n={"en-ca": f"Fixture {case['name']}"},
            days=int(case.get("term_days", case["net"])),
            discount_pct=D(case["pct"]),
            discount_days=int(case["window"]),
        )
    made = approve_bill(
        bill(
            books,
            [("1", "1000.00")],
            tax="purchase.ON.standard",
            supplier_invoice_no="FX-COF",
            terms=term,
            due_date=DAY + dt.timedelta(days=int(case["net"])),
        ),
        books["owner"],
    )
    found = for_bill(made, today=DAY + dt.timedelta(days=1))
    assert found.state == "open"
    assert found.pay_now == D(case["pay_now"]) and found.discount == D(case["saving"])
    if case["expect_pct"] is None:
        assert found.annual_cost is None
        return
    assert found.annual_cost is not None
    by_hand = D(case["expect_pct"])
    assert found.annual_cost.pct == by_hand
    assert _formula(D(case["pct"]), int(case["net"]), int(case["window"])) == by_hand
    assert found.annual_cost.formula["key"] == "finance.cost_of_forgoing_discount"
