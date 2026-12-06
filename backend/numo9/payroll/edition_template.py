"""The Numo9 payroll edition template (N-12-T01): one definition, three file formats.

A payroll **edition** is one publication of the statutory payroll figures — e.g. "T4127 January
2026" — as data (ADR-0015, ``docs/payroll/edition-template.md``). This module is the single
source of the template's layout: the sheet and column definitions below drive the blank XLSX
template (``build_template_workbook``), the JSON schema (``json_schema``, committed as
``numo9/payroll/data/edition-template.schema.json``), the parser (N-12-T04) and the validators
(N-12-T05).

Sheets (XLSX worksheet names, JSON top-level keys, CSV ``sheet`` column values):

- ``metadata`` — ``key`` / ``value`` rows: tax year, edition name, effective date, source and the
  confirmation statement;
- ``federal`` — the federal tax brackets: ``lower``, ``upper`` (empty on the last), ``rate`` R and
  constant K;
- ``provinces`` — the same per province / territory (V and KP), one ``jurisdiction`` column;
- ``provincial_constants`` — named provincial figures (basic personal amount, Ontario surtax…);
- ``statutory`` — CPP, CPP2, EI, Quebec EI, QPP, QPP2 and QPIP figures;
- ``misc`` — named federal figures (basic personal amount, Canada employment amount…);
- ``claim_codes`` — TD1 claim codes per jurisdiction (from / to / TC).

Every data sheet has an optional ``note`` column: where the figure comes from and whether it is
confirmed. Amounts are dollars with up to 2 decimals; **rates are fractions** (``0.0595`` for
5.95 %) with up to 6 decimals.

CSV: one file, every row with a ``sheet`` column naming its sheet and the union of the columns
(each sheet reads only its own columns).
"""

from __future__ import annotations

import io
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .jurisdictions import ALL_JURISDICTIONS, PROVINCES

TEMPLATE_VERSION = "1"
SCHEMA_PATH = Path(__file__).parent / "data" / "edition-template.schema.json"

# Column kinds.
TEXT = "text"
INTEGER = "integer"
DATE = "date"
AMOUNT = "amount"  # dollars, ≥ 0, up to 2 decimals
RATE = "rate"  # a fraction, up to 6 decimals
NUMBER = "number"  # a named constant: an amount or a rate, up to 6 decimals
JURISDICTION = "jurisdiction"
PROVINCE = "province"
PLAN = "plan"
CODE = "code"  # a lower-case identifier


@dataclass(frozen=True)
class Column:
    name: str
    kind: str
    required: bool
    description: str


@dataclass(frozen=True)
class SheetSpec:
    name: str
    description: str
    columns: tuple[Column, ...]

    @property
    def column_names(self) -> tuple[str, ...]:
        return tuple(c.name for c in self.columns)


NOTE = Column("note", TEXT, False, "Source of the figure and whether it is confirmed.")

METADATA = SheetSpec(
    "metadata",
    "One row per key: what the edition is and where its figures come from.",
    (
        Column("key", TEXT, True, "One of the metadata keys below."),
        Column("value", TEXT, True, "The key's value."),
    ),
)

#: metadata key → (kind, required, description)
METADATA_KEYS: dict[str, tuple[str, bool, str]] = {
    "tax_year": (INTEGER, True, "The calendar tax year the edition is for, e.g. 2026."),
    "edition_name": (TEXT, True, "The publication's name, e.g. 'T4127 January 2026'."),
    "effective_from": (DATE, True, "First pay date the edition applies to (YYYY-MM-DD)."),
    "source": (TEXT, True, "The publications the figures were taken from (T4127, TP-1015.F…)."),
    "confirmation": (
        TEXT,
        True,
        "Who confirmed the figures, e.g. 'as confirmed by client/CRA T4127'.",
    ),
    "confirmed": (TEXT, False, "'yes' once the client confirmed every figure, else 'no'."),
    "notes": (TEXT, False, "Anything the reviewer must know (open questions, missing tables)."),
}

FEDERAL = SheetSpec(
    "federal",
    "Federal income tax brackets (T4127 table of rates R and constants K).",
    (
        Column("lower", AMOUNT, True, "Taxable income from (the first bracket starts at 0)."),
        Column("upper", AMOUNT, False, "Taxable income up to; empty on the last bracket."),
        Column("rate", RATE, True, "Rate R as a fraction (0.14 for 14 %)."),
        Column("constant", AMOUNT, True, "Constant K of the bracket."),
        NOTE,
    ),
)

PROVINCIAL = SheetSpec(
    "provinces",
    "Provincial and territorial brackets (T4127 V / KP; Quebec from TP-1015.F).",
    (
        Column("jurisdiction", PROVINCE, True, "Province or territory code (AB … YT)."),
        Column("lower", AMOUNT, True, "Taxable income from (the first bracket starts at 0)."),
        Column("upper", AMOUNT, False, "Taxable income up to; empty on the last bracket."),
        Column("rate", RATE, True, "Rate V as a fraction."),
        Column("constant", AMOUNT, True, "Constant KP of the bracket."),
        NOTE,
    ),
)

PROVINCIAL_CONSTANTS = SheetSpec(
    "provincial_constants",
    "Named provincial / territorial figures.",
    (
        Column("jurisdiction", PROVINCE, True, "Province or territory code."),
        Column("code", CODE, True, "One of the provincial constant codes."),
        Column("value", NUMBER, True, "Amount in dollars or rate as a fraction."),
        NOTE,
    ),
)

STATUTORY = SheetSpec(
    "statutory",
    "Pension, employment-insurance and parental-insurance figures.",
    (
        Column("plan", PLAN, True, "CPP, CPP2, EI, EI_QC, QPP, QPP2 or QPIP."),
        Column("code", CODE, True, "One of the plan's codes."),
        Column("value", NUMBER, True, "Amount in dollars or rate as a fraction."),
        NOTE,
    ),
)

MISC = SheetSpec(
    "misc",
    "Named federal figures.",
    (
        Column("code", CODE, True, "One of the federal constant codes."),
        Column("value", NUMBER, True, "Amount in dollars or rate as a fraction."),
        NOTE,
    ),
)

CLAIM_CODES = SheetSpec(
    "claim_codes",
    "TD1 claim codes per jurisdiction: total claim amount from / to and the TC used.",
    (
        Column("jurisdiction", JURISDICTION, True, "FED or a province / territory code."),
        Column("code", INTEGER, True, "Claim code 0 … 10."),
        Column("claim_from", AMOUNT, True, "Total claim amount from."),
        Column("claim_to", AMOUNT, False, "Total claim amount to; empty on the last code."),
        Column("tc", AMOUNT, True, "The claim amount (TC / TCP) the code stands for."),
        NOTE,
    ),
)

SHEETS: tuple[SheetSpec, ...] = (
    METADATA,
    FEDERAL,
    PROVINCIAL,
    PROVINCIAL_CONSTANTS,
    STATUTORY,
    MISC,
    CLAIM_CODES,
)
SHEETS_BY_NAME: dict[str, SheetSpec] = {s.name: s for s in SHEETS}

#: plan → {code: (required, description)}
STATUTORY_CODES: dict[str, dict[str, tuple[bool, str]]] = {
    "CPP": {
        "rate": (True, "Employee (= employer) contribution rate."),
        "base_rate": (False, "Base part of the rate (for the K2 credit)."),
        "ympe": (True, "Year's maximum pensionable earnings."),
        "basic_exemption": (True, "Annual basic exemption."),
        "max_contribution": (True, "Maximum annual employee contribution."),
    },
    "CPP2": {
        "rate": (True, "Second additional contribution rate."),
        "yampe": (True, "Year's additional maximum pensionable earnings."),
        "max_contribution": (True, "Maximum annual employee CPP2 contribution."),
    },
    "EI": {
        "rate": (True, "Employee premium rate outside Quebec."),
        "mie": (True, "Maximum annual insurable earnings."),
        "max_premium": (True, "Maximum annual employee premium outside Quebec."),
        "employer_multiplier": (True, "Employer premium = employee premium × this."),
    },
    "EI_QC": {
        "rate": (True, "Employee premium rate in Quebec."),
        "max_premium": (True, "Maximum annual employee premium in Quebec."),
    },
    "QPP": {
        "rate": (True, "Employee (= employer) QPP contribution rate."),
        "base_rate": (False, "Base part of the rate."),
        "ympe": (True, "Maximum pensionable earnings."),
        "basic_exemption": (True, "Annual basic exemption."),
        "max_contribution": (True, "Maximum annual employee contribution."),
    },
    "QPP2": {
        "rate": (True, "Additional QPP contribution rate."),
        "yampe": (True, "Additional maximum pensionable earnings."),
        "max_contribution": (True, "Maximum annual employee QPP2 contribution."),
    },
    "QPIP": {
        "employee_rate": (True, "Employee QPIP premium rate."),
        "employer_rate": (True, "Employer QPIP premium rate."),
        "max_insurable": (True, "Maximum insurable earnings."),
        "max_employee": (True, "Maximum annual employee premium."),
        "max_employer": (True, "Maximum annual employer premium."),
    },
}
PLANS: tuple[str, ...] = tuple(STATUTORY_CODES)

#: code → (required, description)
MISC_CODES: dict[str, tuple[bool, str]] = {
    "bpaf_max": (True, "Federal basic personal amount (maximum)."),
    "bpaf_min": (True, "Federal basic personal amount (minimum, at high income)."),
    "bpaf_phaseout_start": (False, "Net income where the BPAF starts to decrease."),
    "bpaf_phaseout_end": (False, "Net income where the BPAF reaches its minimum."),
    "cea": (True, "Canada employment amount."),
    "quebec_abatement": (True, "Refundable Quebec abatement (fraction of basic federal tax)."),
    "lcf_rate": (False, "Labour-sponsored funds credit rate."),
    "lcf_max": (False, "Labour-sponsored funds credit maximum."),
    # Automobile benefit (N-03-T09, CRA T4130 method): optional; the calculator names a missing
    # figure instead of using a built-in number.
    "auto_standby_rate": (False, "Standby charge: share of the car's cost per 30-day period."),
    "auto_standby_rate_sales": (
        False,
        "Standby charge rate for employees mainly selling or leasing automobiles.",
    ),
    "auto_lease_numerator": (False, "Leased car: standby charge = lease cost × numerator ÷ …"),
    "auto_lease_denominator": (False, "… ÷ denominator (2 ÷ 3 of the lease cost)."),
    "auto_period_days": (False, "Days in one standby-charge period (30)."),
    "auto_reduced_km_per_period": (
        False,
        "Reduced standby charge: personal kilometres allowed per 30-day period.",
    ),
    "auto_business_use_threshold": (
        False,
        "Reduced standby charge and 50 % method: business use above this share.",
    ),
    "auto_operating_rate": (False, "Operating expense benefit per personal kilometre."),
    "auto_operating_rate_sales": (
        False,
        "Operating expense benefit per kilometre, employees mainly selling or leasing cars.",
    ),
    "auto_operating_election": (
        False,
        "Optional operating benefit: this share of the standby charge (written election).",
    ),
    # CPP / QPP age limits (N-04-T05): contributions start the month after the minimum age and
    # stop after the month of the maximum age; the engine names a missing figure.
    "cpp_min_age": (False, "CPP: contributions start the month after this birthday (18)."),
    "cpp_max_age": (False, "CPP: contributions stop after the month of this birthday (70)."),
    "qpp_min_age": (False, "QPP: contributions start the month after this birthday (18)."),
    "qpp_max_age": (False, "QPP: contributions stop after the month of this birthday."),
}

#: code → (required, description); ``bpa`` is required for every province / territory.
PROVINCIAL_CONSTANT_CODES: dict[str, tuple[bool, str]] = {
    "bpa": (True, "Provincial / territorial basic personal amount."),
    "bpa_min": (False, "Basic personal amount at high income (where it is phased out)."),
    "bpa_phaseout_start": (False, "Net income where the basic personal amount starts to fall."),
    "bpa_phaseout_end": (False, "Net income where it reaches bpa_min."),
    "surtax_threshold_1": (False, "Ontario surtax: first threshold of basic provincial tax."),
    "surtax_rate_1": (False, "Ontario surtax: rate over the first threshold."),
    "surtax_threshold_2": (False, "Ontario surtax: second threshold."),
    "surtax_rate_2": (False, "Ontario surtax: rate over the second threshold."),
    "tax_reduction_basic": (False, "Basic provincial tax reduction amount (ON S, BC S)."),
    "tax_reduction_dependant": (False, "Tax reduction amount per dependant (ON)."),
    "tax_reduction_threshold": (False, "Income where the tax reduction starts to fall (BC)."),
    "tax_reduction_rate": (False, "Rate the tax reduction falls by (BC)."),
    "low_income_reduction": (False, "Low-income tax reduction maximum."),
    "low_income_threshold": (False, "Income where the low-income reduction starts to fall."),
    "low_income_rate": (False, "Rate the low-income reduction falls by."),
    "employment_amount": (False, "Provincial employment amount (YT CEA equivalent)."),
    # Alberta supplemental credit K5P and provincial LSVCC credit LCP (N-04-T15).
    "supplemental_credit_threshold": (
        False,
        "Supplemental credit (AB K5P): K1P + K2P above this amount …",
    ),
    "supplemental_credit_rate": (False, "… are credited at this rate."),
    "lcp_rate": (False, "Labour-sponsored funds credit rate (LCP)."),
    "lcp_max": (False, "Labour-sponsored funds credit maximum (LCP)."),
    # Quebec deduction for workers (N-04-T16, Revenu Québec TP-1015.F factor H).
    "worker_deduction_rate": (False, "Quebec deduction for workers: rate of remuneration."),
    "worker_deduction_max": (False, "Quebec deduction for workers: annual maximum."),
    # Ontario Health Premium (N-04-T13, T4127 factor V2): tier N applies above its threshold —
    # premium = min(max_N, max_(N-1) + rate_N × (A − threshold_N)).
    **{
        f"health_premium_{name}_{tier}": (False, f"Health premium tier {tier}: {text}.")
        for tier in range(1, 6)
        for name, text in (
            ("threshold", "taxable income it applies above"),
            ("rate", "rate on the income above the threshold"),
            ("max", "the premium's maximum in the tier"),
        )
    },
}

REQUIRED_STATUTORY: frozenset[tuple[str, str]] = frozenset(
    (plan, code)
    for plan, codes in STATUTORY_CODES.items()
    for code, (req, _d) in codes.items()
    if req
)
REQUIRED_MISC: frozenset[str] = frozenset(c for c, (req, _d) in MISC_CODES.items() if req)
REQUIRED_PROVINCIAL: frozenset[str] = frozenset(
    c for c, (req, _d) in PROVINCIAL_CONSTANT_CODES.items() if req
)

# ---- JSON schema ---------------------------------------------------------------------------

_DECIMAL_PATTERN = r"^-?\d+(\.\d+)?$"


def _column_schema(column: Column) -> dict[str, Any]:
    if column.kind in (AMOUNT, RATE, NUMBER):
        schema: dict[str, Any] = {
            "oneOf": [{"type": "number"}, {"type": "string", "pattern": _DECIMAL_PATTERN}]
        }
    elif column.kind == INTEGER:
        schema = {"type": "integer"}
    elif column.kind == JURISDICTION:
        schema = {"type": "string", "enum": list(ALL_JURISDICTIONS)}
    elif column.kind == PROVINCE:
        schema = {"type": "string", "enum": list(PROVINCES)}
    elif column.kind == PLAN:
        schema = {"type": "string", "enum": list(PLANS)}
    elif column.kind == CODE:
        schema = {"type": "string", "pattern": r"^[a-z][a-z0-9_]*$"}
    else:
        schema = {"type": "string"}
    if not column.required:
        schema = {"anyOf": [schema, {"type": "null"}]}
    return {**schema, "description": column.description}


def json_schema() -> dict[str, Any]:
    """The JSON Schema (draft 2020-12) of a JSON edition file."""
    metadata_props: dict[str, Any] = {}
    for key, (kind, _required, description) in METADATA_KEYS.items():
        prop: dict[str, Any]
        if kind == INTEGER:
            prop = {"type": "integer"}
        elif kind == DATE:
            prop = {"type": "string", "format": "date"}
        else:
            prop = {"type": "string"}
        metadata_props[key] = {**prop, "description": description}
    properties: dict[str, Any] = {
        "template_version": {"const": TEMPLATE_VERSION},
        "metadata": {
            "type": "object",
            "description": METADATA.description,
            "properties": metadata_props,
            "required": [k for k, (_k, req, _d) in METADATA_KEYS.items() if req],
            "additionalProperties": False,
        },
    }
    for sheet in SHEETS[1:]:
        properties[sheet.name] = {
            "type": "array",
            "description": sheet.description,
            "items": {
                "type": "object",
                "properties": {c.name: _column_schema(c) for c in sheet.columns},
                "required": [c.name for c in sheet.columns if c.required],
                "additionalProperties": False,
            },
        }
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://numo9.ca/schemas/payroll-edition-template.json",
        "title": "Numo9 payroll edition",
        "description": (
            "Statutory payroll figures of one edition (T4127 and related CRA / Revenu Québec "
            "publications). Rates are fractions; amounts are dollars."
        ),
        "type": "object",
        "properties": properties,
        "required": [
            "metadata",
            "federal",
            "provinces",
            "provincial_constants",
            "statutory",
            "misc",
        ],
        "additionalProperties": False,
    }


def schema_text() -> str:
    return json.dumps(json_schema(), indent=2, ensure_ascii=False) + "\n"


# ---- XLSX template -------------------------------------------------------------------------


def build_template_workbook() -> bytes:
    """The blank XLSX template: a ``readme`` sheet, then one worksheet per sheet with its header
    row (the metadata sheet lists its keys with empty values)."""
    from openpyxl import Workbook
    from openpyxl.styles import Font

    book = Workbook()
    readme = book.active
    readme.title = "readme"
    readme.append([f"Numo9 payroll edition template v{TEMPLATE_VERSION}"])
    readme.append(["Rates are fractions (0.0595 = 5.95 %). Amounts are dollars."])
    readme.append(["Every value must be confirmed against the CRA / Revenu Québec publication."])
    readme.append([])
    readme.append(["sheet", "description"])
    for sheet in SHEETS:
        readme.append([sheet.name, sheet.description])
    readme.append([])
    readme.append(["sheet", "code", "required", "description"])
    for key, (_kind, req, desc) in METADATA_KEYS.items():
        readme.append(["metadata", key, "yes" if req else "no", desc])
    for plan, codes in STATUTORY_CODES.items():
        for code, (req, desc) in codes.items():
            readme.append([f"statutory ({plan})", code, "yes" if req else "no", desc])
    for code, (req, desc) in MISC_CODES.items():
        readme.append(["misc", code, "yes" if req else "no", desc])
    for code, (req, desc) in PROVINCIAL_CONSTANT_CODES.items():
        readme.append(["provincial_constants", code, "yes" if req else "no", desc])
    readme["A1"].font = Font(bold=True)
    for sheet in SHEETS:
        ws = book.create_sheet(sheet.name)
        ws.append(list(sheet.column_names))
        for cell in ws[1]:
            cell.font = Font(bold=True)
        if sheet is METADATA:
            for key in METADATA_KEYS:
                ws.append([key, None])
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def csv_columns() -> tuple[str, ...]:
    """The columns of a CSV edition file: ``sheet`` then the union of every sheet's columns."""
    names: list[str] = ["sheet"]
    for sheet in SHEETS:
        for name in sheet.column_names:
            if name not in names:
                names.append(name)
    return tuple(names)
