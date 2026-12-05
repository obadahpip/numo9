"""Shared helpers of the payroll tests (N-12, N-01)."""

from __future__ import annotations

import datetime as dt
import hashlib
from typing import Any

from numo9.payroll.models import PayrollEdition, SourceFormat


def make_edition(**kwargs: Any) -> PayrollEdition:
    """A draft edition with a unique checksum (no figures)."""
    name = kwargs.pop("name", "T4127 January 2026")
    values: dict[str, Any] = {
        "tax_year": 2026,
        "effective_from": dt.date(2026, 1, 1),
        "source_format": SourceFormat.JSON,
        "source_name": "edition.json",
        "checksum": hashlib.sha256(
            f"{name}-{PayrollEdition._base_manager.count()}-{kwargs}".encode()
        ).hexdigest(),
        **kwargs,
    }
    edition = PayrollEdition(name=name, **values)
    edition.save()
    return edition


def sample_payload(tax_year: int = 2026, effective_from: str = "2026-01-01") -> dict[str, Any]:
    """A complete, internally consistent edition (JSON form) — synthetic figures for tests, not
    the seeded editions (numo9/payroll/data/editions)."""
    from numo9.payroll.jurisdictions import PROVINCES

    def brackets(rates: list[str], thresholds: list[str]) -> list[dict[str, Any]]:
        from decimal import Decimal

        rows: list[dict[str, Any]] = []
        lower = "0"
        k = Decimal(0)
        bounds = [*thresholds, None]
        for index, rate in enumerate(rates):
            if index:
                k += (Decimal(rate) - Decimal(rates[index - 1])) * Decimal(lower)
            rows.append(
                {
                    "lower": lower,
                    "upper": bounds[index],
                    "rate": rate,
                    "constant": str(k.quantize(Decimal("1"))),
                }
            )
            lower = bounds[index] or lower
        return rows

    provinces: list[dict[str, Any]] = []
    constants: list[dict[str, Any]] = []
    for code in PROVINCES:
        for row in brackets(["0.05", "0.10"], ["50000"]):
            provinces.append({"jurisdiction": code, **row})
        constants.append({"jurisdiction": code, "code": "bpa", "value": "12000"})
    return {
        "template_version": "1",
        "metadata": {
            "tax_year": tax_year,
            "edition_name": f"Test edition {effective_from}",
            "effective_from": effective_from,
            "source": "Synthetic test figures",
            "confirmation": "as confirmed by client/CRA T4127",
            "confirmed": "no",
        },
        "federal": brackets(
            ["0.14", "0.205", "0.26", "0.29", "0.33"], ["58523", "117045", "181440", "258482"]
        ),
        "provinces": provinces,
        "provincial_constants": constants,
        "statutory": [
            {"plan": "CPP", "code": "rate", "value": "0.0595"},
            {"plan": "CPP", "code": "ympe", "value": "74600"},
            {"plan": "CPP", "code": "basic_exemption", "value": "3500"},
            {"plan": "CPP", "code": "max_contribution", "value": "4230.45"},
            {"plan": "CPP2", "code": "rate", "value": "0.04"},
            {"plan": "CPP2", "code": "yampe", "value": "85000"},
            {"plan": "CPP2", "code": "max_contribution", "value": "416.00"},
            {"plan": "EI", "code": "rate", "value": "0.0163"},
            {"plan": "EI", "code": "mie", "value": "68900"},
            {"plan": "EI", "code": "max_premium", "value": "1123.07"},
            {"plan": "EI", "code": "employer_multiplier", "value": "1.4"},
            {"plan": "EI_QC", "code": "rate", "value": "0.013"},
            {"plan": "EI_QC", "code": "max_premium", "value": "895.70"},
            {"plan": "QPP", "code": "rate", "value": "0.063"},
            {"plan": "QPP", "code": "ympe", "value": "74600"},
            {"plan": "QPP", "code": "basic_exemption", "value": "3500"},
            {"plan": "QPP", "code": "max_contribution", "value": "4479.30"},
            {"plan": "QPP2", "code": "rate", "value": "0.04"},
            {"plan": "QPP2", "code": "yampe", "value": "85000"},
            {"plan": "QPP2", "code": "max_contribution", "value": "416.00"},
            {"plan": "QPIP", "code": "employee_rate", "value": "0.0043"},
            {"plan": "QPIP", "code": "employer_rate", "value": "0.00602"},
            {"plan": "QPIP", "code": "max_insurable", "value": "103000"},
            {"plan": "QPIP", "code": "max_employee", "value": "442.90"},
            {"plan": "QPIP", "code": "max_employer", "value": "620.06"},
        ],
        "misc": [
            {"code": "bpaf_max", "value": "16452"},
            {"code": "bpaf_min", "value": "14829"},
            {"code": "cea", "value": "1501"},
            {"code": "quebec_abatement", "value": "0.165"},
        ],
        "claim_codes": [
            {"jurisdiction": "FED", "code": 0, "claim_from": "0", "claim_to": "0", "tc": "0"},
            {"jurisdiction": "FED", "code": 1, "claim_from": "0", "tc": "16452"},
        ],
    }


def payload_bytes(payload: dict[str, Any]) -> bytes:
    import json

    return json.dumps(payload).encode()


def payload_xlsx(payload: dict[str, Any]) -> bytes:
    """The same edition as an XLSX workbook in the template layout."""
    import io

    from openpyxl import Workbook

    from numo9.payroll.edition_template import SHEETS

    book = Workbook()
    book.active.title = "readme"
    for sheet in SHEETS:
        ws = book.create_sheet(sheet.name)
        ws.append(list(sheet.column_names))
        if sheet.name == "metadata":
            for key, value in payload["metadata"].items():
                ws.append([key, value])
            continue
        for row in payload.get(sheet.name, []):
            ws.append([row.get(c) for c in sheet.column_names])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def payload_csv(payload: dict[str, Any]) -> bytes:
    import csv
    import io

    from numo9.payroll.edition_template import SHEETS, csv_columns

    columns = csv_columns()
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns)
    writer.writeheader()
    for key, value in payload["metadata"].items():
        writer.writerow({"sheet": "metadata", "key": key, "value": value})
    for sheet in SHEETS[1:]:
        for row in payload.get(sheet.name, []):
            writer.writerow(
                {"sheet": sheet.name, **{k: v for k, v in row.items() if v is not None}}
            )
    return buffer.getvalue().encode()


def year_2025_payload() -> dict[str, Any]:
    """A consistent 2025 edition: the sample with 2025 CPP/QPP earnings limits (YMPE 71,300,
    YAMPE 81,200) — synthetic, for year-boundary tests."""
    payload = sample_payload(tax_year=2025, effective_from="2025-01-01")
    values = {
        ("CPP", "ympe"): "71300",
        ("CPP", "max_contribution"): "4034.10",
        ("CPP2", "yampe"): "81200",
        ("CPP2", "max_contribution"): "396.00",
        ("QPP", "ympe"): "71300",
        ("QPP", "max_contribution"): "4271.40",
        ("QPP2", "yampe"): "81200",
        ("QPP2", "max_contribution"): "396.00",
    }
    for row in payload["statutory"]:
        row["value"] = values.get((row["plan"], row["code"]), row["value"])
    return payload
