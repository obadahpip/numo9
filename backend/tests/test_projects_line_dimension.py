"""J-01-T03 — the project dimension on journal lines and source-document lines.

Acceptance: the migration of the partitioned journal-line table rolls back and forward (nullable
column, no default, partial index); a project chosen on a line reaches the posted journal line —
manual journals, invoices, bills (the holdback line keeps it) and expense claims (through the
reimbursement bill); reversals and copies keep it. The "no lock over 5 s on 1M rows" check is a
staging performance check and isn't run here (the migration's docstring explains the design).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from numo9.ledger.models import JournalLine
from numo9.ledger.services import post_journal, reverse
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account
from tests.project_helpers import project

pytestmark = pytest.mark.django_db
D = Decimal


def _columns(table: str) -> set[str]:
    with connection.cursor() as cursor:
        return {c.name for c in connection.introspection.get_table_description(cursor, table)}


def _index(name: str) -> str | None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT indexdef FROM pg_indexes WHERE indexname = %s", [name])
        row = cursor.fetchone()
    return str(row[0]) if row else None


@pytest.mark.django_db(transaction=True)
def test_migration_rolls_back_and_forward_on_the_partitioned_table() -> None:
    from numo9.partitioning import is_partitioned

    with connection.cursor() as cursor:
        assert is_partitioned(cursor, "ledger_journalline")
    index = _index("ledger_line_project_idx")
    assert index is not None and "WHERE (project_id IS NOT NULL)" in index
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT is_nullable, column_default FROM information_schema.columns "
            "WHERE table_name = 'ledger_journalline' AND column_name = 'project_id'"
        )
        assert cursor.fetchone() == ("YES", None)  # no default: adding it rewrites nothing
    executor = MigrationExecutor(connection)
    executor.migrate([("ledger", "0024_tax_adjustment_category")])
    assert "project_id" not in _columns("ledger_journalline")
    assert _index("ledger_line_project_idx") is None
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(executor.loader.graph.leaf_nodes())
    assert "project_id" in _columns("ledger_journalline")
    for table in ("sales_invoiceline", "purchases_billline", "purchases_expenseclaimline"):
        assert "project_id" in _columns(table)


def test_a_manual_journal_line_keeps_its_project_and_the_reversal_too() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    reno = project(org)
    with org_context(org):
        bank = account(org, "1000", "Chequing", subtype="bank")
        materials = account(org, "5100", "Materials")
        entry = post_journal(
            JournalSpec(
                date=dt.date(2026, 11, 4),
                lines=(
                    LineSpec(materials, debit=D("120.00"), project=reno),
                    LineSpec(bank, credit=D("120.00")),
                ),
            )
        )
        lines = list(JournalLine.objects.filter(entry=entry).order_by("line_no"))
        assert [line.project_id for line in lines] == [reno.pk, None]
        undo = reverse(entry)
        back = list(JournalLine.objects.filter(entry=undo).order_by("line_no"))
        assert [line.project_id for line in back] == [reno.pk, None]
        assert back[0].credit == D("120.00")


def test_an_invoice_line_project_reaches_the_journal() -> None:
    from numo9.sales.models import InvoiceLine
    from numo9.sales.posting import approve, recalculate
    from tests.reminder_helpers import reminder_books
    from tests.sales_helpers import draft

    books = reminder_books()
    org = books["org"]
    reno = project(org, contact=books["customers"]["ON"])
    fit = project(org, "FIT-07", "Store fit-out")
    invoice = draft(books, [("1", "1000", "sales.ON.standard"), ("2", "250", "sales.ON.standard")])
    with org_context(org):
        first, second = invoice.lines.order_by("position")
        InvoiceLine.objects.filter(pk=first.pk).update(project=reno)
        InvoiceLine.objects.filter(pk=second.pk).update(project=fit)  # split across projects
        invoice = recalculate(invoice)
    approved = approve(invoice, books["owner"])
    with org_context(org):
        revenue = JournalLine.objects.filter(
            entry=approved.journal_entry, account=books["revenue"]
        ).order_by("line_no")
        assert [(line.project_id, line.credit) for line in revenue] == [
            (reno.pk, D("1000.00")),
            (fit.pk, D("500.00")),
        ]
        others = JournalLine.objects.filter(entry=approved.journal_entry).exclude(
            account=books["revenue"]
        )
        assert all(line.project_id is None for line in others)  # AR and tax lines


def test_a_bill_line_project_reaches_the_journal_with_a_holdback() -> None:
    from numo9.purchases.bill_posting import approve
    from numo9.purchases.bills import recalculate
    from numo9.purchases.models import BillLine
    from tests.bill_helpers import bill, bill_books

    books = bill_books()
    org = books["org"]
    reno = project(org)
    made = bill(
        books,
        [("1", "1000")],
        supplier_invoice_no="NT-311",
        holdback_type="percent",
        holdback_value=D("10"),
    )
    with org_context(org):
        BillLine.objects.filter(document=made).update(project=reno)
        made = recalculate(made)
    approved = approve(made, books["owner"])
    with org_context(org):
        rows = JournalLine.objects.filter(entry=approved.journal_entry)
        expense = rows.get(account=books["expense"])
        assert expense.project_id == reno.pk and expense.debit == D("1000.00")
        assert {r.project_id for r in rows.exclude(pk=expense.pk)} == {None}


def test_an_expense_claim_line_project_reaches_the_reimbursement_bill() -> None:
    from numo9.ledger.models import Account
    from numo9.purchases import expense_claims as flow
    from numo9.rbac.models import ApprovalLimit
    from tests.expense_helpers import add_line, expense_org, make_claim

    org, who = expense_org()
    reno = project(org)
    with org_context(org):
        ApprovalLimit.objects.create(
            user=who["adviser"], doc_type="expense_claim", max_amount=D("5000")
        )
        office = Account.objects.get(code="6080")
    claim = make_claim(org, who["owner"], created_by=who["owner"])
    add_line(claim, merchant="Staples", account=office, amount=D("56.50"), project=reno)
    approved = flow.approve(flow.submit(claim, who["owner"]), who["adviser"])
    assert approved.bill is not None
    with org_context(org):
        bill_line = approved.bill.lines.get()
        assert bill_line.project_id == reno.pk
        line = JournalLine.objects.get(entry=approved.bill.journal_entry, account=office)
        assert line.project_id == reno.pk


def test_copying_an_invoice_keeps_the_line_projects() -> None:
    from numo9.sales.copying import copy_document
    from numo9.sales.models import InvoiceLine
    from tests.reminder_helpers import reminder_books
    from tests.sales_helpers import draft

    books = reminder_books()
    org = books["org"]
    reno = project(org)
    invoice = draft(books, [("1", "100", "")])
    with org_context(org):
        InvoiceLine.objects.filter(document=invoice).update(project=reno)
    copy = copy_document(invoice, "invoice")
    with org_context(org):
        assert [line.project_id for line in copy.lines.all()] == [reno.pk]


def test_a_project_with_lines_cannot_be_hard_deleted() -> None:
    from django.db.models import ProtectedError

    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    reno = project(org)
    with org_context(org):
        bank = account(org, "1000", "Chequing", subtype="bank")
        materials = account(org, "5100", "Materials")
        post_journal(
            JournalSpec(
                date=dt.date(2026, 11, 4),
                lines=(
                    LineSpec(materials, debit=D("1.00"), project=reno.pk),
                    LineSpec(bank, credit=D("1.00")),
                ),
            )
        )
        with pytest.raises(ProtectedError):
            reno.delete()
