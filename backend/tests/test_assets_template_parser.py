"""I-04-T03: depreciation template files (CSV + example CSV, or one XLSX with a "Worked example"
sheet) → staging rows; the client furniture file parses with 0 errors."""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from numo9.assets.template_parser import parse_template

from .template_helpers import classes_bytes, example_bytes, furniture_xlsx

CATEGORIES = [
    "Furniture and fixtures",
    "Computer equipment",
    "Vehicles",
    "Machinery and equipment",
    "Leasehold improvements",
    "Buildings",
]
EXPECTED_COLUMNS = {
    "Asset category": "category",
    "Description": "label",
    "Method": "book_method",
    "Rate %": "rate",
    "Life (months)": "life_months",
    "Convention": "convention",
    "Residual %": "residual_pct",
    "CCA class": "cca_class_no",
    "Half-year rule": "half_year_rule",
}


def _check_furniture(parsed: object) -> None:
    assert parsed.problems == []  # type: ignore[attr-defined]
    assert parsed.columns == EXPECTED_COLUMNS  # type: ignore[attr-defined]
    rows = parsed.rows  # type: ignore[attr-defined]
    assert [r.get("category") for r in rows] == CATEGORIES
    assert [r.number for r in rows] == [2, 3, 4, 5, 6, 7]
    furniture = rows[0]
    assert furniture.values == {
        "category": "Furniture and fixtures",
        "label": "Office furniture, fixtures and shop fittings",
        "book_method": "Declining balance",
        "rate": "20",
        "life_months": "",
        "convention": "Full month",
        "residual_pct": "0",
        "cca_class_no": "8",
        "half_year_rule": "Yes",
    }
    assert rows[4].get("life_months") == "60" and rows[4].get("rate") == ""
    assert parsed.example_columns == {  # type: ignore[attr-defined]
        "Category": "category",
        "Cost": "cost",
        "In-service date": "in_service_date",
        "Fiscal year end": "fiscal_year_end",
        "Fiscal year": "year",
        "Amortization": "charge",
        "Closing NBV": "closing_nbv",
    }
    example = parsed.example_rows  # type: ignore[attr-defined]
    assert [r.get("year") for r in example] == ["2026", "2027", "2028"]
    assert example[0].get("cost") == "10,000.00"
    assert example[0].get("in_service_date") == "2026-07-01"
    assert [r.get("charge") for r in example] == ["1,000.00", "1,800.00", "1,440.00"]


def test_client_furniture_csv_parses_with_zero_errors() -> None:
    parsed = parse_template(
        classes_bytes(),
        "client_furniture_classes.csv",
        example_data=example_bytes(),
        example_filename="client_furniture_example.csv",
    )
    assert parsed.format == "csv"
    _check_furniture(parsed)


def test_client_furniture_xlsx_parses_with_zero_errors() -> None:
    parsed = parse_template(furniture_xlsx(), "client_furniture.xlsx")
    assert parsed.format == "xlsx" and parsed.has_example
    _check_furniture(parsed)


def test_french_headers_and_a_given_mapping() -> None:
    french = (
        "Type d'immobilisation;Méthode;Taux (%);Durée de vie (mois);Catégorie DPA;"
        "Règle de la demi-année\r\nMobilier;dégressif;20;;8;oui\r\n"
    ).encode()
    parsed = parse_template(french, "modele.csv")
    assert parsed.problems == []
    assert parsed.columns == {
        "Type d'immobilisation": "category",
        "Méthode": "book_method",
        "Taux (%)": "rate",
        "Durée de vie (mois)": "life_months",
        "Catégorie DPA": "cca_class_no",
        "Règle de la demi-année": "half_year_rule",
    }
    assert parsed.rows[0].get("cca_class_no") == "8" and not parsed.has_example
    custom = b"Kind,How,Pct,Tax\r\nFurniture,DB,20,8\r\n"
    unmapped = parse_template(custom, "odd.csv")
    assert {p.code for p in unmapped.problems} == {"imports.mapping.required_missing"}
    mapped = parse_template(
        custom,
        "odd.csv",
        columns={"Kind": "category", "How": "book_method", "Pct": "rate", "Tax": "cca_class_no"},
    )
    assert mapped.problems == [] and mapped.rows[0].values["rate"] == "20"


def test_blank_rows_skipped_no_rows_reported_and_unreadable_file_refused() -> None:
    blank = b"Category,Book method,CCA class\r\n,,\r\nFurniture,DB,8\r\n,,\r\n"
    parsed = parse_template(blank, "t.csv")
    assert [r.number for r in parsed.rows] == [3]
    empty = parse_template(b"Category,Book method,CCA class\r\n", "t.csv")
    assert [p.code for p in empty.problems] == ["assets.templates.no_rows"]
    twice = parse_template(
        b"Category,Book method,CCA class\r\nA,DB,8\r\n",
        "t.csv",
        columns={"Category": "category", "Book method": "category", "CCA class": "cca_class_no"},
    )
    assert "imports.mapping.field_twice" in {p.code for p in twice.problems}
    with pytest.raises(ValidationError):
        parse_template(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest", "old.xls")
