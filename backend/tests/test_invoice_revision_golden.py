"""D-03b-T24 — the golden revision scenario (``numo9.sales.golden``), the D-03b acceptance end to
end: invoice 101 (CAD 1,130.00) edited to 1,017.00 produces 101-1; AR for the customer changes
by exactly −113.00 and GST/HST payable by −13.00; the GL has two JEs linked to the revision
(the reversal of 101's journal and the new posting), each balanced, the trial balance still
zero; the tax report for the period reflects 1,017.00 only; 101 stays viewable — superseded, its
own PDF watermarked, its diff against 101-1 — and the API shows 101-1 as current. The
management command builds the same scenario for the exit demo."""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from io import StringIO
from typing import Any

import pypdf
import pytest
from django.core.management import call_command
from django.db.models import Sum
from django.test import Client

from numo9.ledger.models import JournalEntry, JournalLine
from numo9.reports.engine import registry
from numo9.sales.golden import REASON, build_revision_golden
from numo9.sales.models import Invoice, InvoiceRevision
from numo9.sales.pdf import render_revision_pdf
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import DAY, sales_books

pytestmark = pytest.mark.django_db
D = Decimal


def balance(org: Any, role: str, **filters: Any) -> Decimal:
    with org_context(org):
        net = JournalLine.objects.filter(account__system_role=role, **filters).aggregate(
            net=Sum("debit") - Sum("credit")
        )["net"]
    return D(net or 0)


@pytest.fixture
def scenario() -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    customer = books["customers"]["ON"]
    org = books["org"]
    built = build_revision_golden(org, books["owner"], customer, date=DAY)
    return {**books, "customer": customer, "scenario": built}


def test_golden_revision_101_to_101_1(scenario: dict[str, Any]) -> None:
    org, customer = scenario["org"], scenario["customer"]
    built = scenario["scenario"]
    invoice, original, revision = built.invoice, built.original, built.revision

    # 101 at 1,130.00 → 101-1 at 1,017.00
    assert (original.number_display, original.total, original.tax_total) == (
        "101",
        D("1130.00"),
        D("130.00"),
    )
    assert (revision.number_display, revision.total, revision.tax_total, revision.reason) == (
        "101-1",
        D("1017.00"),
        D("117.00"),
        REASON,
    )
    assert (invoice.number, invoice.total) == ("101", D("1017.00"))
    assert invoice.current_revision_id == revision.pk

    # two JEs linked to the revision: 101's journal reversed, the new one posted; balanced
    with org_context(org):
        first = original.journal_post
        reversal, posting = revision.journal_reversal, revision.journal_post
        assert reversal is not None and posting is not None and first is not None
        assert len({first.pk, reversal.pk, posting.pk}) == 3
        assert JournalEntry.objects.get(pk=first.pk).status == "reversed"
        for entry in (first, reversal, posting):
            lines = JournalLine.objects.filter(entry=entry)
            totals = lines.aggregate(dr=Sum("debit"), cr=Sum("credit"))
            assert totals["dr"] == totals["cr"]
        invoice_journals = JournalEntry.objects.filter(
            pk__in=[first.pk, reversal.pk, posting.pk]
        ).count()
        assert invoice_journals == 3

    # AR for Acme −113.00 (1,130.00 → 1,017.00); GST/HST −13.00 (130.00 → 117.00)
    def moved(role: str, entries: list[JournalEntry]) -> Decimal:
        return balance(org, role, entry__in=entries)

    assert moved("ar", [first]) == D("1130.00")
    assert moved("ar", [reversal, posting]) == D("-113.00")
    assert balance(org, "ar", contact=customer) == D("1017.00")
    assert moved("gst_hst_payable", [reversal, posting]) == D("13.00")  # a credit balance falls
    assert -balance(org, "gst_hst_payable") == D("117.00")
    with org_context(org):  # the trial balance is still zero
        tb = JournalLine.objects.aggregate(dr=Sum("debit"), cr=Sum("credit"))
    assert tb["dr"] == tb["cr"]

    # the tax report for the period reflects 1,017.00 only
    period = {"date_from": DAY.replace(day=1).isoformat(), "date_to": _month_end(DAY).isoformat()}
    result = registry.get("tax_detail").run(org, period)
    (row,) = [r for r in result.rows if r.kind == "row"]
    assert row.values[:2] == [D("900.00"), D("117.00")]
    net, tax = row.values[0], row.values[1]
    assert net is not None and tax is not None and net + tax == D("1017.00")
    assert "101-1" in row.label

    # 101 remains viewable and is marked superseded
    with org_context(org):
        original.refresh_from_db()
        assert original.superseded_at is not None
        assert InvoiceRevision.objects.filter(invoice=invoice).count() == 2
    pages = pypdf.PdfReader(io.BytesIO(render_revision_pdf(original))).pages
    assert "Superseded" in " ".join(page.extract_text() for page in pages)


def test_the_api_shows_101_1_current_and_101_superseded(scenario: dict[str, Any]) -> None:
    client = Client()
    client.force_login(scenario["owner"])
    invoice = scenario["scenario"].invoice
    url = f"/api/v1/o/{scenario['org'].public_id}/invoices/{invoice.public_id}"
    detail = client.get(url).json()
    shown = (detail["number_display"], detail["revision"], detail["total"])
    assert shown == ("101-1", 1, "1017.00")
    listed = client.get(f"{url}/revisions").json()["revisions"]
    chain = [(r["number_display"], r["current"]) for r in listed]
    assert chain == [("101-1", True), ("101", False)]
    assert listed[1]["superseded_at"] is not None
    diff = client.get(f"{url}/revisions/1/diff").json()
    assert diff["totals"]["total"]["delta"] == "-113.00"
    assert diff["totals"]["tax_total"]["delta"] == "-13.00"
    assert [(row["line"], row["change"]) for row in diff["lines"]] == [(1, "changed")]
    assert client.get(f"{url}/pdf", {"revision": "0"}).status_code == 200


def test_the_demo_command_builds_the_scenario() -> None:
    books = sales_books("Golden Demo Inc.")
    people(books["org"])
    out = StringIO()
    call_command("seed_revision_scenario", str(books["org"].public_id), stdout=out)
    assert out.getvalue().strip() == "Invoice 101 (1130.00) revised to 101-1 (1017.00)."
    with org_context(books["org"]):
        assert Invoice.objects.get(number="101").total == D("1017.00")


def _month_end(day: dt.date) -> dt.date:
    following = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return following - dt.timedelta(days=1)
