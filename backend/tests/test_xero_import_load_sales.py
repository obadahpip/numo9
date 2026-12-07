"""T-01-T36 — loader: sales invoices and credit notes after the conversion date (multi-row
grouping, tax exclusive / inclusive, per-line rounding, Xero number kept) posted via D-03a /
D-06: totals equal the file to the cent, journals balanced, numbers preserved; property: the
sum of the lines equals the total."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.ledger.models import JournalLine
from numo9.sales.models import CreditNote, Invoice
from numo9.tenancy.context import org_context
from numo9.xero_import.models import ExternalRef
from tests.xero_dataset import Dataset, Line, sample
from tests.xero_import_helpers import decided_batch, import_org, run_loaders

pytestmark = pytest.mark.django_db
LOAD = ("chart_of_accounts", "contacts", "opening_balances", "open_receivables", "sales_invoices")


def balanced(entry: object) -> bool:
    lines = JournalLine.objects.filter(entry=entry)
    return sum((ln.debit for ln in lines), Decimal(0)) == sum(
        (ln.credit for ln in lines), Decimal(0)
    )


def test_invoices_and_credit_notes_post_with_xero_numbers_and_totals() -> None:
    data = sample()
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    report = run_loaders(batch, *LOAD)["sales_invoices"]
    assert report.counts["reject"] == 0, report.rejects
    assert report.counts["create"] == 3
    assert report.totals["variances"] == []
    with org_context(org):
        expected = {d.number: d.total for d in data.documents if d.sales}
        invoices = {i.number: i for i in Invoice.objects.filter(is_opening=False)}
        notes = {n.number: n for n in CreditNote.objects.all()}
        assert set(invoices) == {"INV-0101", "INV-0102"} and set(notes) == {"CN-0001"}
        for number, document in {**invoices, **notes}.items():
            assert document.total == expected[number]  # equal to the file, to the cent
            assert document.status != "draft" and document.journal_entry_id is not None
            assert balanced(document.journal_entry)
            lines = document.lines.all()
            assert sum((ln.net + ln.tax_amount for ln in lines), Decimal(0)) == document.total
        assert ExternalRef.objects.filter(external_type="sales_invoice").count() == 2
    again = run_loaders(batch, "sales_invoices")["sales_invoices"]
    assert (again.counts["create"], again.counts["skip"]) == (0, 3)


def test_inclusive_drafts_before_conversion_and_changed_totals() -> None:
    data = sample()
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    from numo9.xero_import.models import ImportRow

    with org_context(org):
        rows = ImportRow.objects.filter(batch=batch, file__export_type="sales_invoices")
        for row in rows:
            if row.parsed["number"] == "INV-0102":  # tax inclusive: 10 × 157.635 incl.
                row.parsed = {
                    **row.parsed,
                    "amounts_are": "inclusive",
                    "unit_amount": "157.64",
                    "total": "1576.40",
                }
            if row.parsed["number"] == "CN-0001":
                row.parsed = {**row.parsed, "date": "2026-06-25"}  # before the conversion
            row.save(update_fields=["parsed"])
    report = run_loaders(batch, *LOAD)["sales_invoices"]
    assert report.counts["reject"] == 0, report.rejects
    assert report.totals["before_conversion"] == "1"
    with org_context(org):
        inclusive = Invoice.objects.get(number="INV-0102")
        assert inclusive.tax_mode == "inclusive" and inclusive.total == Decimal("1576.40")
        assert not CreditNote.objects.exists()
        # Changed in Xero after the import: refused with the reason, never overwritten.
        row = rows.filter(parsed__number="INV-0101").first()
        assert row is not None
        row.parsed = {**row.parsed, "total": "9999.00"}
        row.save(update_fields=["parsed"])
    again = run_loaders(batch, "sales_invoices")["sales_invoices"]
    assert again.counts["reject"] == 1 and "changed in Xero" in again.rejects[0]["reason"]


amounts = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("999.99"), places=2)
quantities = st.integers(min_value=1, max_value=9)


@settings(
    max_examples=8, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    st.lists(
        st.tuples(quantities, amounts, st.sampled_from(["4000", "4100"])), min_size=1, max_size=5
    )
)
def test_property_sum_of_lines_equals_total(lines: list[tuple[int, Decimal, str]]) -> None:
    data = Dataset()
    customer = data.contact("Property Customer")
    data.close_opening()
    data.document(
        "invoice",
        customer,
        "INV-9001",
        dt.date(2026, 7, 9),
        [Line(f"L{n}", Decimal(q), p, a) for n, (q, p, a) in enumerate(lines)],
    )
    org = import_org()
    batch = decided_batch(org, data.files(month_end_tbs=False))
    report = run_loaders(batch, "chart_of_accounts", "contacts", "sales_invoices")["sales_invoices"]
    assert report.counts["reject"] == 0, report.rejects
    with org_context(org):
        invoice = Invoice.objects.get(number="INV-9001")
        assert (
            sum((ln.net + ln.tax_amount for ln in invoice.lines.all()), Decimal(0)) == invoice.total
        )
        assert invoice.total == data.documents[0].total  # Xero's per-line rounding
        assert balanced(invoice.journal_entry)
