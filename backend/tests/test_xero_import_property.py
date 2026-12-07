"""T-01-T55 — property suite: for random Xero datasets (Hypothesis) — import, then Numo9's trial
balance equals Xero's at the conversion date and every month-end (tie-out 0.00, every contact's
receivables / payables tie); a re-import changes nothing; undo restores the pre-import books.

Each example is a whole migration (chart, contacts, opening balances with open invoices and
bills, invoices, credit notes, bills, partial / full / over-payments, spend and receive money,
transfers, journals) through the real loaders, so an example takes seconds: the number of
examples comes from ``XERO_PROPERTY_EXAMPLES`` (default 5 in the everyday suite; the acceptance
run is 500 — the nightly job sets it).
"""

from __future__ import annotations

import datetime as dt
import os
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.contacts.models import Contact
from numo9.ledger.models import JournalLine
from numo9.sales.models import Invoice
from numo9.tenancy.context import org_context
from numo9.xero_import.dryrun import run_dry_run
from numo9.xero_import.importer import run_import
from numo9.xero_import.tieout import tieout
from numo9.xero_import.undo import undo_batch
from tests.xero_dataset import Dataset, Line
from tests.xero_import_helpers import OWNERS, decided_batch, import_org

pytestmark = pytest.mark.django_db
EXAMPLES = int(os.environ.get("XERO_PROPERTY_EXAMPLES", "5"))
JULY, AUGUST = dt.date(2026, 7, 1), dt.date(2026, 8, 1)

money = st.decimals(min_value=Decimal("1.00"), max_value=Decimal("2500.00"), places=2)
days = st.integers(min_value=0, max_value=61)  # 1 July … 31 August


def day(offset: int) -> dt.date:
    return JULY + dt.timedelta(days=offset)


@st.composite
def datasets(draw: Any) -> Dataset:
    data = Dataset()
    customers = [data.contact(f"Customer {n}") for n in range(draw(st.integers(1, 3)))]
    suppliers = [data.contact(f"Supplier {n}", "supplier") for n in range(draw(st.integers(1, 2)))]
    # The opening bank balance covers every outflow the dataset can draw (bills, spend money, a
    # transfer, fee journals ≈ 48,500): an overdrawn Numo9 bank needs a person's reason (the cash
    # guard), so an overdraft is a dry-run reject, not part of this property.
    data.balance(
        "1010", draw(st.decimals(min_value=Decimal("50000"), max_value=Decimal("90000"), places=2))
    )
    data.balance("3000", "-100.00")
    for n in range(draw(st.integers(0, 2))):
        total = draw(money)
        data.open_invoice(
            draw(st.sampled_from(customers)),
            f"INV-0{n:03d}",
            dt.date(2026, 6, 10 + n),
            total,
            total,
        )
    for n in range(draw(st.integers(0, 2))):
        total = draw(money)
        data.open_bill(
            draw(st.sampled_from(suppliers)), f"OB-{n:03d}", dt.date(2026, 6, 12 + n), total, total
        )
    data.close_opening()
    for n in range(draw(st.integers(0, 4))):
        lines = [
            Line(
                f"L{i}",
                Decimal(draw(st.integers(1, 5))),
                draw(money),
                draw(st.sampled_from(["4000", "4100"])),
            )
            for i in range(draw(st.integers(1, 3)))
        ]
        when = day(draw(days))
        invoice = data.document(
            "invoice", draw(st.sampled_from(customers)), f"INV-{n + 100}", when, lines
        )
        paid = draw(st.sampled_from(["none", "part", "full", "over"]))
        if paid != "none":
            amount = {
                "part": (invoice.total / 2).quantize(Decimal("0.01")),
                "full": invoice.total,
                "over": invoice.total + Decimal("10.00"),
            }[paid]
            data.pay(
                invoice, min(when + dt.timedelta(days=draw(st.integers(0, 10))), day(61)), amount
            )
    if draw(st.booleans()) and data.documents:
        target = data.documents[0]
        data.document(
            "credit_note",
            target.contact,
            "CN-001",
            day(draw(days)),
            [Line("Credit", Decimal("1"), Decimal("10.00"), "4000")],
        )
    for n in range(draw(st.integers(0, 3))):
        when = day(draw(days))
        bill = data.document(
            "bill",
            draw(st.sampled_from(suppliers)),
            f"B-{n}",
            when,
            [
                Line(
                    "Stock",
                    Decimal(draw(st.integers(1, 4))),
                    draw(money),
                    draw(st.sampled_from(["5000", "6100", "6200"])),
                )
            ],
        )
        if draw(st.booleans()):
            data.pay(
                bill, min(when + dt.timedelta(days=draw(st.integers(0, 10))), day(61)), bill.total
            )
    for n in range(draw(st.integers(0, 3))):
        if draw(st.booleans()):
            data.spend(
                day(draw(days)),
                draw(st.sampled_from(suppliers)),
                draw(st.sampled_from(["6200", "6300"])),
                draw(money),
                f"S-{n}",
            )
        else:
            data.receive(
                day(draw(days)), draw(st.sampled_from(customers)), "4100", draw(money), f"R-{n}"
            )
    if draw(st.booleans()):
        data.transfer(
            day(draw(days)),
            draw(st.decimals(min_value=Decimal("10"), max_value=Decimal("900"), places=2)),
        )
    for _n in range(draw(st.integers(0, 2))):
        amount = draw(money)
        data.journal(
            day(draw(days)), "Bank fees", [("6300", amount, "Fee"), ("1010", -amount, "Fee")]
        )
    data.last = max(data.last or AUGUST, AUGUST)  # month-end trial balances through August
    return data


def books() -> dict[str, Any]:
    tb: dict[str, Decimal] = {}
    for line in JournalLine.objects.filter(entry__status__in=["posted", "reversed"]).select_related(
        "account"
    ):
        tb[line.account.code] = tb.get(line.account.code, Decimal(0)) + line.debit - line.credit
    return {
        "tb": {k: v for k, v in tb.items() if v},
        "contacts": Contact.objects.filter(status="active", deleted_at__isnull=True).count(),
        "invoices": Invoice.objects.filter(deleted_at__isnull=True).exclude(status="void").count(),
    }


@settings(
    max_examples=EXAMPLES,
    deadline=None,
    suppress_health_check=[
        HealthCheck.function_scoped_fixture,
        HealthCheck.too_slow,
        HealthCheck.data_too_large,
    ],
)
@given(datasets())
def test_import_ties_out_reimport_changes_nothing_undo_restores(data: Dataset) -> None:
    migrate_and_undo(data)


def test_overpayment_is_not_allocated_to_a_later_invoice() -> None:
    """Found by the 500-example run: an overpayment of 10.00 on 6 July was allocated to an
    invoice dated 11 August, so the receivables aging at 31 July missed the customer's credit."""
    data = Dataset()
    customer = data.contact("Customer 0")
    data.balance("1010", "65713.57")
    data.balance("3000", "-100.00")
    data.close_opening()
    data.document(
        "invoice",
        customer,
        "INV-100",
        dt.date(2026, 8, 11),
        [Line("L0", Decimal("3"), Decimal("2.28"), "4000")],
    )
    early = data.document(
        "invoice", customer, "INV-101", JULY, [Line("L0", Decimal("1"), Decimal("2383.31"), "4000")]
    )
    data.pay(early, dt.date(2026, 7, 6), early.total + Decimal("10.00"))
    data.last = AUGUST
    migrate_and_undo(data)


def migrate_and_undo(data: Dataset) -> None:
    org = import_org("Property Ltd")
    owner = OWNERS[org.pk]
    batch = decided_batch(org, data.files())
    with org_context(org):
        before = books()
        report = run_dry_run(batch, user=owner)
        assert report["can_import"], [r for t in report["by_type"] for r in t["rejects"]][:5]
        batch.refresh_from_db()
        first = run_import(batch, user=owner)
        assert first["counts"]["reject"] == 0
        result = tieout(batch)
        bad = [
            (d["date"], r) for d in result["dates"] for r in d["rows"] if r["difference"] != "0.00"
        ]
        assert result["difference"] == "0.00", (bad, result["subledgers"])
        imported = books()
        again = run_import(batch, user=owner)
        assert (again["counts"]["create"], again["counts"]["update"]) == (0, 0)
        assert books() == imported  # re-import changes nothing
        undo_batch(batch, user=owner, reason="Property test")
        assert books() == before  # undo restores
