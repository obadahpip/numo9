"""L-02-T10 — deliverable acceptance: a lead schedule in the tax book equals the tax-book TB.

A working paper with one row per account (code, name, =TB(code, year end, "tax"), the prior
balance and the year's movement with GLBAL / GL) is refreshed through the API and compared, row
by row, with ``numo9.ledger.trial_balance("tax")`` — the same figures the Trial Balance report
shows; the total is 0 and the debit / credit columns equal the TB's totals. The accounting-book
schedule differs exactly by the book-tax difference.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.ledger.models import Book
from numo9.ledger.trial_balance import trial_balance
from numo9.sheets.models import CellData
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.sheet_helpers import first_sheet, workbook
from tests.sheet_ledger_helpers import YEAR_END, build_ledger

pytestmark = pytest.mark.django_db


def lead_schedule(codes: list[str], book: str) -> dict[str, Any]:
    cells: dict[str, Any] = {"A1": "Account", "C1": "Balance", "D1": "Opening", "E1": "Movement"}
    for i, code in enumerate(codes, start=2):
        cells[f"A{i}"] = code
        cells[f"C{i}"] = {"f": f'=TB(A{i},"{YEAR_END}","{book}")', "z": "currency"}
        cells[f"D{i}"] = {"f": f'=GLBAL(A{i},"2025-12-31","{book}")'}
        cells[f"E{i}"] = {"f": f'=GL(A{i},"2026-01-01","{YEAR_END}","{book}")'}
        cells[f"F{i}"] = {"f": f"=IF(C{i}>0,C{i},0)"}
        cells[f"G{i}"] = {"f": f"=IF(C{i}<0,-C{i},0)"}
        cells[f"H{i}"] = {"f": f"=ROUND(D{i}+E{i}-C{i},2)"}  # roll-forward check: 0
    last = len(codes) + 1
    cells[f"A{last + 1}"] = "Total"
    # doubles: Σ of cents carries ~1e-13 (spec §4) — a working paper rounds its check total
    cells[f"C{last + 1}"] = {"f": f"=ROUND(SUM(C2:C{last}),2)"}
    cells[f"F{last + 1}"] = {"f": f"=SUM(F2:F{last})"}
    cells[f"G{last + 1}"] = {"f": f"=SUM(G2:G{last})"}
    cells[f"I{last + 1}"] = {"f": f'=TB("*","{YEAR_END}","{book}")'}
    return cells


@pytest.mark.parametrize("book", [Book.TAX, Book.ACCOUNTING])
def test_the_lead_schedule_equals_the_trial_balance_of_its_book(book: str) -> None:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    who = people(org)
    with org_context(org):
        build_ledger(org)
        tb = trial_balance(book, as_of=YEAR_END)
    codes = [row.code for row in tb.rows]
    paper = workbook(org, f"Lead schedule — {book} book 2026", period_end=YEAR_END)
    sheet = first_sheet(paper)
    with org_context(org):
        CellData.objects.filter(worksheet=sheet).update(cells=lead_schedule(codes, book))
    client = Client()
    client.force_login(who["owner"])
    response = client.post(f"/api/v1/o/{org.public_id}/sheets/{paper.public_id}/refresh")
    assert response.status_code == 200, response.content
    values = response.json()["tabs"][0]["values"]

    for i, row in enumerate(tb.rows, start=2):
        assert Decimal(str(values[f"C{i}"])) == row.balance, row.code
        assert Decimal(str(values[f"F{i}"])) == row.debit_balance, row.code
        assert Decimal(str(values[f"G{i}"])) == row.credit_balance, row.code
        assert values[f"H{i}"] == 0, row.code
    total = len(tb.rows) + 2
    assert values[f"C{total}"] == 0 and tb.total_balance == 0
    assert Decimal(str(values[f"F{total}"])) == sum(r.debit_balance for r in tb.rows)
    assert Decimal(str(values[f"G{total}"])) == sum(r.credit_balance for r in tb.rows)
    assert values[f"I{total}"] == 0

    by_code = {r.code: r.balance for r in tb.rows}
    expected_amort = Decimal("1500.00") if book == Book.TAX else Decimal("1000.00")
    assert by_code["6400"] == expected_amort  # the book-tax difference shows in its book only
    assert by_code["1810"] == -expected_amort
