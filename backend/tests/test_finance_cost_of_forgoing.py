"""FN-04-T05 — cost of forgoing a bill's early-payment discount (the "pay now or later" banner).

Fixture (wireframe FN-04.2): a bill of 1,000.00 + HST 130.00 = 1,130.00 on 2/10 net 30, dated
15 Jun 2026 — pay 1,107.40 by 25 Jun (save 22.60) or 1,130.00 on 15 Jul (20 more days of credit);
cost of waiting 37.24 % a year from finance.cost_of_forgoing_discount. Also the captured, missed
and no-banner states, a payment date choice, an end-of-month term using the bill's own days, and
the client's approved organisation version replacing the Numo9 default.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.contacts.models import PaymentTerm
from numo9.finance.cost_of_forgoing import CAPTURED, MISSED, NONE, OPEN, for_bill
from numo9.finance.formula_defaults import COST_OF_FORGOING_KEY
from numo9.formulas import services
from numo9.purchases import bill_payments
from numo9.purchases.bill_posting import approve
from numo9.tenancy.context import org_context
from tests.bill_helpers import DAY, bill
from tests.payment_helpers import fund, payment_books

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = payment_books()
    fund(books)
    with org_context(books["org"]):
        books["term"] = PaymentTerm.objects.get(code="2_10_net_30")
    return books


def _bill(books: dict[str, Any], number: str = "NL-88412", **fields: Any) -> Any:
    made = bill(
        books,
        [("1", "1000.00")],
        tax="purchase.ON.standard",
        supplier_invoice_no=number,
        terms=fields.pop("terms", books["term"]),
        **fields,
    )
    return approve(made, books["owner"])


def test_open_bill_banner_values_are_exact(books: dict[str, Any]) -> None:
    found = for_bill(_bill(books), today=DAY + dt.timedelta(days=2))
    assert found.state == OPEN
    data = found.as_dict()
    assert data["amount_due"] == "1130.00"
    assert data["discount"] == "22.60"
    assert data["pay_now"] == "1107.40"
    assert data["pay_later"] == "1130.00"
    assert data["discount_until"] == "2026-06-25"
    assert data["due_date"] == "2026-07-15"
    assert (data["discount_pct"], data["discount_days"], data["net_days"]) == ("2", 10, 30)
    assert data["extra_days"] == 20
    assert data["days_left"] == 8
    assert data["annual_cost_pct"] == "37.24"
    formula = data["formula"]
    assert formula["key"] == COST_OF_FORGOING_KEY and formula["is_default"]
    assert formula["expression"] == "(d/(1-d))*(365/(N-D))"
    assert formula["inputs"] == {"d": "0.02", "N": "30", "D": "10"}
    assert D(data["annual_cost"]).quantize(D("0.000001")) == D("0.372449")


def test_payment_date_choices(books: dict[str, Any]) -> None:
    made = _bill(books)
    inside = for_bill(made, today=DAY, pay_on=DAY + dt.timedelta(days=10)).as_dict()
    assert (inside["pay_on_discount"], inside["pay_on_amount"]) == ("22.60", "1107.40")
    after = for_bill(made, today=DAY, pay_on=DAY + dt.timedelta(days=30)).as_dict()
    assert (after["pay_on_discount"], after["pay_on_amount"]) == ("0.00", "1130.00")


def test_captured_missed_and_no_banner(books: dict[str, Any]) -> None:
    paid = _bill(books, "NL-1")
    bill_payments.pay_bill(paid, books["bank"], DAY + dt.timedelta(days=5), D("1107.40"))
    paid.refresh_from_db()
    found = for_bill(paid, today=DAY + dt.timedelta(days=6))
    assert (found.state, found.discount, found.captured_on) == (
        CAPTURED,
        D("22.60"),
        DAY + dt.timedelta(days=5),
    )
    assert found.annual_cost is not None and found.annual_cost.pct == D("37.24")

    late = _bill(books, "NL-2")
    found = for_bill(late, today=DAY + dt.timedelta(days=11))
    assert (found.state, found.discount, found.pay_now) == (MISSED, D("22.60"), None)
    assert found.as_dict()["amount_due"] == "1130.00"

    with org_context(books["org"]):
        net30 = PaymentTerm.objects.get(code="net_30")
    assert for_bill(_bill(books, "NL-3", terms=net30), today=DAY).state == NONE
    draft = bill(books, [("1", "10.00")], supplier_invoice_no="NL-4", terms=books["term"])
    assert for_bill(draft, today=DAY).state == NONE


def test_net_days_come_from_the_bill_dates(books: dict[str, Any]) -> None:
    # 2/10 with the bill due 60 days after its date: (0.02/0.98) × 365/50 = 14.90 %.
    made = _bill(books, "NL-5", due_date=DAY + dt.timedelta(days=60))
    found = for_bill(made, today=DAY)
    assert (found.net_days, found.extra_days) == (60, 50)
    assert found.annual_cost is not None and found.annual_cost.pct == D("14.90")
    # The window reaching the due date gains no credit: no figure.
    short = _bill(books, "NL-6", due_date=DAY + dt.timedelta(days=10))
    assert for_bill(short, today=DAY).annual_cost is None


def test_client_formula_replaces_the_default(books: dict[str, Any]) -> None:
    org = books["org"]
    with org_context(org):
        draft = services.create_draft(
            key=COST_OF_FORGOING_KEY,
            name="Client — 360-day year",
            expression="(d/(1-d))*(360/(N-D))",
            inputs=[
                {"name": "d", "unit": "ratio", "min": "0", "max": "0.99", "sample": "0.02"},
                {"name": "N", "unit": "days", "min": "1", "sample": "30"},
                {"name": "D", "unit": "days", "min": "0", "sample": "10"},
            ],
            effective_from=dt.date(2026, 1, 1),
            output_unit="ratio/year",
            organisation=org,
            user=books["buyer"],
        )
        services.approve(draft, books["owner"])
    found = for_bill(_bill(books, "NL-7"), today=DAY)
    assert found.annual_cost is not None
    assert found.annual_cost.pct == D("36.73")  # 0.02/0.98 × 360/20
    assert found.annual_cost.formula["scope"] == "organisation"
    assert not found.annual_cost.formula["is_default"]
