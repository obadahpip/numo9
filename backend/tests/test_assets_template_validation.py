"""I-04-T04: template validation — each invalid case reported with its row and column; the client
furniture template validates with 0 errors."""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from openpyxl import load_workbook

from numo9.assets.template_parser import parse_template
from numo9.assets.template_validation import category_key, validate_template

from .template_helpers import classes_bytes, example_bytes

pytestmark = pytest.mark.django_db

HEADERS = (
    "Category,Book method,Rate (%),Useful life (months),Convention,Residual (%),CCA class,"
    "Half-year rule"
)
GOOD = "Furniture and fixtures,DB,20,,Full month,0,8,Yes"
EXAMPLE = (
    "Category,Cost,In-service date,Fiscal year end,Fiscal year,Amortization,Closing NBV\r\n"
    "furniture,10000,2026-07-01,12-31,2026,1000.00,9000.00\r\n"
)


def report(*rows: str, example: str | None = EXAMPLE, tax_year: int = 2026) -> Any:
    data = "\r\n".join((HEADERS, *rows)).encode() + b"\r\n"
    parsed = parse_template(
        data, "t.csv", example_data=example.encode() if example is not None else None
    )
    return validate_template(parsed, tax_year)


def test_client_furniture_template_validates_with_zero_errors() -> None:
    parsed = parse_template(
        classes_bytes(), "classes.csv", example_data=example_bytes(), example_filename="ex.csv"
    )
    result = validate_template(parsed, 2026)
    assert result.errors == [] and result.problems == [] and result.ok
    assert [r.category for r in result.rows] == [
        "furniture",
        "computer",
        "vehicles",
        "machinery",
        "leasehold",
        "building",
    ]
    furniture = result.row_for("Furniture and fixtures")
    assert furniture is not None
    assert (furniture.book_method, furniture.rate, furniture.life_months) == (
        "db",
        Decimal("20.00"),
        None,
    )
    assert (furniture.cca_class_no, furniture.half_year_rule) == ("8", True)
    leasehold = result.row_for("leasehold")
    assert leasehold is not None and (leasehold.book_method, leasehold.life_months) == ("sl", 60)
    assert leasehold.rate is None and leasehold.half_year_rule is False
    example = result.example
    assert example is not None and example.category == "furniture"
    assert example.cost == Decimal("10000.00") and example.in_service_date == dt.date(2026, 7, 1)
    assert [(y.year, str(y.charge), str(y.closing_nbv)) for y in example.years] == [
        (2026, "1000.00", "9000.00"),
        (2027, "1800.00", "7200.00"),
        (2028, "1440.00", "5760.00"),
    ]
    assert example.as_json()["fiscal_year_end"] == "12-31"


@pytest.mark.parametrize(
    ("row", "column", "code"),
    [
        (",DB,20,,,,8,", "Category", "category_required"),
        ("Furniture,straight,20,,,,8,", "Book method", "book_method"),
        ("Furniture,DB,150,,,,8,", "Rate (%)", "rate"),  # rate > 100 %
        ("Furniture,DB,0,,,,8,", "Rate (%)", "rate"),
        ("Furniture,DB,twenty,,,,8,", "Rate (%)", "rate"),
        ("Furniture,DB,,,,,8,", "Rate (%)", "rate_required"),
        ("Furniture,DB,20,60,,,8,", "Useful life (months)", "life_not_used"),
        ("Furniture,SL,,,,,8,", "Useful life (months)", "life_required"),
        ("Furniture,SL,20,60,,,8,", "Rate (%)", "rate_not_used"),
        ("Furniture,SL,,1201,,,8,", "Useful life (months)", "life"),
        ("Furniture,SL,,5.5,,,8,", "Useful life (months)", "life"),
        ("Furniture,DB,20,,quarterly,,8,", "Convention", "convention"),
        ("Furniture,DB,20,,,100,8,", "Residual (%)", "residual"),
        ("Furniture,DB,20,,,-1,8,", "Residual (%)", "residual"),
        ("Furniture,DB,20,,,,99,", "CCA class", "cca_class"),  # unknown CCA class
        ("Furniture,DB,20,,,,,", "CCA class", "cca_class_required"),
        ("Furniture,DB,20,,,,8,maybe", "Half-year rule", "half_year"),
    ],
)
def test_each_invalid_case_reported_with_row_and_column(row: str, column: str, code: str) -> None:
    result = report(GOOD.replace("Furniture and fixtures", "Vehicles"), row, example=None)
    assert [(e.row, e.column, e.code) for e in result.errors] == [
        (3, column, f"assets.templates.{code}")
    ]
    assert [r.number for r in result.rows] == [2]  # the bad row is left out
    assert not result.ok and result.errors[0].message


def test_duplicate_categories_names_and_keys_fold_together() -> None:
    result = report(GOOD, "Vehicles,DB,30,,,,10,", "furniture,DB,30,,,,8,", example=None)
    assert [(e.row, e.column, e.code) for e in result.errors] == [
        (4, "Category", "assets.templates.duplicate_category")
    ]
    assert "row 2" in result.errors[0].message
    assert [r.category for r in result.rows] == ["furniture", "vehicles"]


def test_class_not_in_force_in_the_tax_year() -> None:
    # Class 53 (manufacturing and processing, 2016-2025) is not in force in 2027.
    ok = report(GOOD, "Machinery,DB,50,,,,53,", example=None, tax_year=2025)
    assert ok.errors == []
    late = report(GOOD, "Machinery,DB,50,,,,53,", example=None, tax_year=2027)
    assert [(e.row, e.code) for e in late.errors] == [(3, "assets.templates.cca_class")]


def test_example_rows_are_validated() -> None:
    bad = (
        "Category,Cost,In-service date,Fiscal year end,Fiscal year,Amortization,Closing NBV\r\n"
        "boats,0,01/07/2026,13-40,2026,x,9000.00\r\n"
        ",,,,2028,1440.00,\r\n"
    )
    result = report(GOOD, example=bad)
    found = {(e.sheet, e.row, e.column, e.code) for e in result.errors}
    assert found == {
        ("example", 2, "Category", "assets.templates.example_category"),
        ("example", 2, "Cost", "assets.templates.example_cost"),
        ("example", 2, "In-service date", "assets.templates.example_date"),
        ("example", 2, "Fiscal year end", "assets.templates.example_year_end"),
        ("example", 2, "Amortization", "assets.templates.example_amount"),
        ("example", 3, "Fiscal year", "assets.templates.example_years"),
        ("example", 3, "Closing NBV", "assets.templates.example_amount"),
    }
    assert result.example is None
    assert report(GOOD, example=None).example is None


def test_errors_download_as_xlsx() -> None:
    result = report(GOOD, "Boats,DB,150,,,,99,")
    sheet = load_workbook(io.BytesIO(result.errors_xlsx())).active
    rows = [tuple(c.value for c in r) for r in sheet.iter_rows()]
    assert rows[0] == ("Sheet", "Row", "Column", "Value", "Reason")
    assert {(r[1], r[2], r[3]) for r in rows[1:]} == {
        (3, "Rate (%)", "150"),
        (3, "CCA class", "99"),
    }


def test_category_keys() -> None:
    assert category_key("  Furniture  and fixtures ") == "furniture"
    assert category_key("COMPUTER") == "computer"
    assert category_key("Shop fittings") == "Shop fittings"
