"""E-05-T06 — field parsers: date (en-CA / fr-CA formats), totals, GST/HST/QST/PST amounts,
BN/GST number, invoice number.

Acceptance: the parser unit fixtures pass (the tables below). Also: OCR repairs, rates and dates
never read as amounts, space-grouped thousands only after a label, item lines, supplier name,
province, currency, credit-note and several-invoices signals, and the analysis of a whole receipt.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.capture import parsers
from numo9.capture.analysis import analyse
from tests.capture_helpers import lines_of, result_of


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("$1,234.56", ["1234.56"]),
        ("1 234,56 $", ["234.56"]),  # an unlabelled line never groups by spaces
        ("56,50 $", ["56.50"]),
        ("1234.56", ["1234.56"]),
        ("1.234,56", ["1234.56"]),
        ("Total (12.00)", ["-12.00"]),
        ("Refund -8.25", ["-8.25"]),
        ("$435. 81", ["435.81"]),  # OCR split
        ("$1,094, 31", ["1094.31"]),
        ("HST 13 % 6.50", ["6.50"]),  # the rate is not an amount
        ("TVQ 9,975 % 82,08 $", ["82.08"]),
        ("Date 2026-11-14 12.00", ["12.00"]),
        ("Stylos, boite de 12 168,14 $", ["168.14"]),
        ("Qty 3", []),
    ],
)
def test_amounts(text: str, expected: list[str]) -> None:
    assert [f"{a:.2f}" for a in parsers.amounts(text)] == expected


def test_spaced_thousands_after_a_label() -> None:
    assert parsers.last_amount("1 028,23 $") == Decimal("1028.23")
    (line,) = lines_of("TOTAL 1 028,23 $")
    assert parsers.labelled_amount(line, parsers.TOTAL) == Decimal("1028.23")


@pytest.mark.parametrize(
    ("text", "language", "expected", "certainty"),
    [
        ("Date 2026-11-14", "en", "2026-11-14", 0.97),
        ("Date: Nov 14, 2026", "en", "2026-11-14", 0.95),
        ("Date 14 Nov 2026", "en", "2026-11-14", 0.95),
        ("14 Nov 2026", "en", "2026-11-14", 0.8075),  # unlabelled: less sure
        ("Date 14 novembre 2026", "fr", "2026-11-14", 0.95),
        ("Le 1er décembre 2026", "fr", "2026-12-01", 0.95),
        ("Le 14 nov. 2026", "fr", "2026-11-14", 0.95),
        ("Date 3 août 2026", "fr", "2026-08-03", 0.95),
        ("Date 14/11/2026", "en", "2026-11-14", 0.9),  # 14 can't be a month
        ("Date 11/14/2026", "en", "2026-11-14", 0.9),
        ("Date 05/11/2026", "fr", "2026-11-05", 0.6),  # ambiguous: day first in French
        ("Date 05/11/2026", "en", "2026-05-11", 0.5),  # ambiguous: month first in English
    ],
)
def test_dates(text: str, language: str, expected: str, certainty: float) -> None:
    found = parsers.document_date(lines_of(text), language)
    assert found is not None and found.value == expected
    assert found.certainty == pytest.approx(certainty)


def test_the_labelled_date_wins_and_due_dates_are_apart() -> None:
    lines = lines_of(
        "Printed 2026-12-01 09:14",
        "Due date: 2026-12-15",
        "Invoice date: 2026-11-14",
    )
    assert parsers.document_date(lines, "en").value == "2026-11-14"  # type: ignore[union-attr]
    assert parsers.due_date(lines, "en").value == "2026-12-15"  # type: ignore[union-attr]
    unlabelled = parsers.document_date(lines_of("Ref 2026-11-14"), "en")
    assert unlabelled is not None and unlabelled.certainty < 0.9


def test_totals_and_taxes_en() -> None:
    lines = lines_of(
        "Paper, 5 reams $39.95",
        "Toner $10.05",
        "Subtotal $50.00",
        "HST 13 % $6.50",
        "TOTAL $56.50",
    )
    assert parsers.subtotal(lines).value == "50.00"  # type: ignore[union-attr]
    assert parsers.total(lines).value == "56.50"  # type: ignore[union-attr]
    assert {k: f.value for k, f in parsers.taxes(lines).items()} == {"hst": "6.50"}


def test_totals_and_taxes_fr() -> None:
    lines = lines_of(
        "Sous-total 894,30 $",
        "TPS 5 % 44,72 $",
        "TVQ 9,975 % 89,21 $",
        "TOTAL 1 028,23 $",
    )
    assert parsers.subtotal(lines).value == "894.30"  # type: ignore[union-attr]
    assert parsers.total(lines).value == "1028.23"  # type: ignore[union-attr]
    assert {k: f.value for k, f in parsers.taxes(lines).items()} == {
        "gst": "44.72",
        "qst": "89.21",
    }


def test_pst_rst_and_the_last_total_wins() -> None:
    lines = lines_of(
        "Subtotal 100.00",
        "GST 5% 5.00",
        "PST 7% 7.00",
        "Total 112.00",
        "Tip 10.00",
        "Amount due 122.00",
        "Total items 3",
    )
    assert {k: f.value for k, f in parsers.taxes(lines).items()} == {"gst": "5.00", "pst": "7.00"}
    assert parsers.total(lines).value == "122.00"  # type: ignore[union-attr]
    rst = parsers.taxes(lines_of("RST 7% 29.66"))
    assert rst["pst"].value == "29.66"


def test_a_registration_line_is_not_a_tax_amount() -> None:
    lines = lines_of("GST/HST No: 123456782 RT0001", "HST 13% 6.50")
    assert {k: f.value for k, f in parsers.taxes(lines).items()} == {"hst": "6.50"}


@pytest.mark.parametrize(
    ("text", "expected", "certainty"),
    [
        ("GST/HST No: 123456782RT0001", "123456782", 0.97),
        ("TPS: 123456782 RT 0001", "123456782", 0.97),
        ("No TPS 123 456 782 RT0001", "123456782", 0.97),
        ("HST # 123456782-RT-0001", "123456782", 0.97),
        ("BN 123456782", "123456782", 0.85),
        ("GST/HST No: 123456789RT0001", "123456789", 0.4),  # check digit fails
    ],
)
def test_business_numbers(text: str, expected: str, certainty: float) -> None:
    found = parsers.business_number(lines_of(text))
    assert found is not None and (found.value, found.certainty) == (expected, certainty)


def test_qst_number_and_no_bn_in_a_phone_number() -> None:
    assert parsers.qst_number(lines_of("TVQ: 1234567890 TQ 0001")).value == (  # type: ignore[union-attr]
        "1234567890TQ0001"
    )
    assert parsers.business_number(lines_of("Tel 416 555 0199")) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Invoice # INV-4821", "INV-4821"),
        ("Invoice No. 4821", "4821"),
        ("Invoice Number: A-77/2026", "A-77/2026"),
        ("Receipt # 000123", "000123"),
        ("Facture no F-889", "F-889"),
        ("No de facture A35916", "A35916"),
        ("N° de facture 5521", "5521"),
        ("Facture 72634", "72634"),
    ],
)
def test_invoice_numbers(text: str, expected: str) -> None:
    found = parsers.invoice_number(lines_of(text))
    assert found is not None and found.value == expected


def test_an_invoice_label_followed_by_a_date_is_not_a_number() -> None:
    assert parsers.invoice_number(lines_of("Invoice date 2026-11-14")) is None


def test_supplier_name_province_currency_language() -> None:
    lines = lines_of(
        "STAPLES CANADA ULC",
        "1 Yonge St, Toronto ON M5E 1E5",
        "GST/HST 123456782 RT0001",
        "Invoice # 4821",
    )
    assert parsers.supplier_name(lines).value == "STAPLES CANADA ULC"  # type: ignore[union-attr]
    assert parsers.province(lines).value == "ON"  # type: ignore[union-attr]
    assert parsers.currency(lines).value == "CAD"
    assert parsers.currency(lines_of("Total USD 12.00")).value == "USD"
    assert parsers.language(lines) == "en"
    assert parsers.language(lines_of("Facture 12", "Sous-total 1,00", "TPS 5 %", "Merci")) == "fr"


def test_signals_credit_note_and_several_invoices() -> None:
    assert "credit_note" in parsers.signals(lines_of("Credit note 12", "Total -10.00"), None)
    many = lines_of("Invoice # 101", "Total 10.00", "Invoice # 102", "Total 20.00")
    assert "several_invoices" in parsers.signals(many, None)
    assert parsers.signals(lines_of("Invoice # 101", "Total 10.00"), None) == []


def test_item_lines_stop_at_the_subtotal() -> None:
    lines = lines_of(
        "Staples", "Paper, 5 reams $39.95", "Toner $10.05", "Subtotal $50.00", "Bag $0.10"
    )
    assert parsers.item_lines(lines, lines[3]) == [
        {"description": "Paper, 5 reams", "amount": "39.95"},
        {"description": "Toner", "amount": "10.05"},
    ]


def test_analysis_of_a_french_receipt() -> None:
    proposal = analyse(
        result_of(
            "Bureau en Gros",
            "6173 rue Principale, Montreal QC",
            "No TPS: 123456782 RT 0001",
            "TVQ: 1234567890TQ0001",
            "No de facture A35916",
            "Date 24 septembre 2026",
            "Stylos 100,00 $",
            "Sous-total 100,00 $",
            "TPS 5 % 5,00 $",
            "TVQ 9,975 % 9,98 $",
            "TOTAL 114,98 $",
        )
    )
    values = {name: c.value for name, c in proposal.fields.items()}
    assert values == {
        "supplier_name": "Bureau en Gros",
        "supplier_bn": "123456782",
        "invoice_number": "A35916",
        "date": "2026-09-24",
        "currency": "CAD",
        "subtotal": "100.00",
        "gst": "5.00",
        "qst": "9.98",
        "tax_total": "14.98",
        "total": "114.98",
    }
    assert proposal.lines == [{"description": "Stylos", "amount": "100.00"}]
    assert proposal.extra["language"] == "fr"
    assert proposal.fields["total"].box is not None
    assert dt.date.fromisoformat(values["date"]).month == 9
