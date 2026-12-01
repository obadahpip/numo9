"""FN-03-T11 — lender statement import (CSV / XLSX / typed in) and match against the schedule (X8).

Acceptance: the fixture statement of the car loan (tests/fixtures/finance/lender_statements/
rbc_vl_0418.csv) is read, stored and compared with the schedule: the 1 Feb 2027 row is flagged —
interest 200.41 vs 198.16, principal 492.47 vs 494.72, balance 33,526.68 vs 33,524.43 — with the
§3.5 message "The lender's statement shows a balance of $33,526.68, but the schedule shows
$33,524.43 after the 1 Feb 2027 payment. Review the payment or record a rate change."; 1 Mar is
flagged for its balance only (0.01 differences are within the tolerance); rows that agree aren't;
the same figures typed in or in an Excel file match the same way; rows only one side has are
listed apart; unreadable files and rows are refused naming the row.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook

from numo9.finance.lender_statements import (
    LenderStatementInvalid,
    manual_rows,
    match_statement,
    read_rows,
    record_statement,
)
from numo9.finance.models import StatementSource
from numo9.tenancy.models import Organisation
from tests.finance_helpers import chart_org
from tests.loan_posting_helpers import active_car_loan

FIXTURE = Path(__file__).parent / "fixtures" / "finance" / "lender_statements" / "rbc_vl_0418.csv"
D = dt.date
FEB = (
    "The lender's statement shows a balance of $33,526.68, but the schedule shows $33,524.43 "
    "after the 1 Feb 2027 payment. Review the payment or record a rate change."
)


@pytest.fixture
def org(db: object) -> Organisation:
    return chart_org()


def test_reading_the_csv_fixture() -> None:
    rows = read_rows(FIXTURE.read_bytes(), "rbc_vl_0418.csv")
    assert [(r.row, r.date, r.balance) for r in rows] == [
        (2, D(2026, 12, 1), Decimal("34511.00")),
        (3, D(2027, 1, 1), Decimal("34019.15")),
        (4, D(2027, 2, 1), Decimal("33526.68")),
        (5, D(2027, 3, 1), Decimal("33029.09")),
    ]
    assert rows[2].interest == Decimal("200.41") and rows[2].payment == Decimal("692.88")


@pytest.mark.django_db
def test_fixture_difference_flagged_with_the_message(org: Organisation) -> None:
    loan = active_car_loan(org)
    statement = record_statement(
        loan,
        read_rows(FIXTURE.read_bytes(), "rbc_vl_0418.csv"),
        source=StatementSource.CSV,
        file_name="rbc_vl_0418.csv",
    )
    assert statement.statement_date == D(2027, 3, 1)
    result = match_statement(statement)
    assert [row.row.date for row in result.differences] == [D(2027, 2, 1), D(2027, 3, 1)]
    february, march = result.differences
    assert {(d.figure, d.lender, d.schedule) for d in february.differences} == {
        ("interest", Decimal("200.41"), Decimal("198.16")),
        ("principal", Decimal("492.47"), Decimal("494.72")),
        ("balance", Decimal("33526.68"), Decimal("33524.43")),
    }
    assert february.message == FEB
    assert result.summary == FEB
    assert [(d.figure, d.difference) for d in march.differences] == [("balance", Decimal("2.26"))]
    assert march.line is not None and march.line.n == 4
    body = result.as_dict()
    assert body["differences"] == 2 and body["not_in_schedule"] == []
    assert body["not_on_statement"] == []
    assert body["rows"][0]["differences"] == [] and body["rows"][0]["message"] == ""


@pytest.mark.django_db
def test_typed_in_and_excel_statements(org: Organisation) -> None:
    loan = active_car_loan(org)
    typed = manual_rows(
        [
            {"date": "1 Dec 2026", "balance": "34,511.00"},
            {"date": "2027-02-01", "interest": "198.16", "balance": "$33,524.43"},
            {"date": "2027-03-15", "payment": "692.88"},
        ]
    )
    result = match_statement(record_statement(loan, typed))
    assert result.differences == []
    assert [row.row.row for row in result.unmatched] == [3]  # 15 Mar: no payment within 3 days
    assert [line.n for line in result.missing] == [2, 4]  # 1 Jan and 1 Mar 2027 aren't on it

    book = Workbook()
    sheet = book.active
    sheet.append(["Date", "Interest", "Principal", "Closing balance"])
    sheet.append([dt.datetime(2027, 1, 1), 201.03, 491.85, 34020.15])
    buffer = io.BytesIO()
    book.save(buffer)
    rows = read_rows(buffer.getvalue(), "statement.xlsx")
    excel = match_statement(record_statement(loan, rows, source=StatementSource.XLSX))
    (row,) = excel.differences
    assert [(d.figure, d.difference) for d in row.differences] == [("balance", Decimal("1.00"))]
    assert row.message.startswith("The lender's statement shows a balance of $34,020.15")


def test_refusals() -> None:
    with pytest.raises(LenderStatementInvalid) as caught:
        read_rows(b"Payment,Balance\n692.88,100\n", "x.csv")
    assert caught.value.code == "finance.lender_statement.no_date_column"
    with pytest.raises(LenderStatementInvalid) as caught:
        read_rows(b"Date,Balance\nsoon,100\n", "x.csv")
    assert caught.value.code == "finance.lender_statement.date"
    assert caught.value.messages[0].startswith("Row 2: “soon” isn't a date.")
    with pytest.raises(LenderStatementInvalid) as caught:
        read_rows(b"Date,Balance\n2027-01-01,lots\n", "x.csv")
    assert caught.value.code == "finance.lender_statement.amount"
    with pytest.raises(LenderStatementInvalid) as caught:
        read_rows(b"%PDF-1.7", "statement.pdf")
    assert caught.value.code == "finance.lender_statement.file_type"
    with pytest.raises(LenderStatementInvalid) as caught:
        manual_rows([{"date": "2027-01-01"}])
    assert caught.value.code == "finance.lender_statement.row_empty"
