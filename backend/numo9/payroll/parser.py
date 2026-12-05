"""Payroll edition files → typed rows with row-level errors (N-12-T04).

``parse_edition(data, filename)`` reads an edition file in the template's layout
(``edition_template``) and returns a ``ParseResult``:

- ``document`` — an ``EditionDocument`` of pydantic rows (``Decimal`` amounts and rates) when the
  file has no error, else ``None``;
- ``errors`` — every problem found, as ``RowError(sheet, row, field, message, code)``: the sheet
  (``""`` for the file as a whole), the row number as the user sees it (the spreadsheet row of an
  XLSX / CSV file; the 1-based item of a JSON array; ``None`` for a whole sheet), the column and a
  message that says what to fix. Parsing goes on after an error so one upload reports them all.

Formats (by content, the extension only confirms it):

- **XLSX** and **CSV** are read with the shared spreadsheet parser (``numo9.imports.parser``:
  encoding and delimiter detection, zip-bomb guard, 25 MB limit, cells as text). XLSX: one
  worksheet per sheet (names case-insensitive; other worksheets such as ``readme`` ignored).
  CSV: one file, the ``sheet`` column says which sheet a row belongs to;
- **JSON**: the object described by ``data/edition-template.schema.json``; numbers are read as
  ``Decimal`` (never ``float``).

Cell rules: amounts are dollars ≥ 0 with at most 2 decimals; rates are fractions 0–1 with at most
6 decimals; named values ≥ 0 with at most 6 decimals; no thousands separators (a comma is refused
— it is ambiguous with a French decimal comma); a ``$`` sign and spaces are tolerated. The
semantic checks across rows (brackets contiguous, maxima consistent…) are N-12-T05's.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import asdict, dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy
from pydantic import BaseModel, BeforeValidator, ConfigDict
from pydantic import ValidationError as PydanticValidationError
from pydantic_core import PydanticCustomError

from numo9.imports.parser import ImportFileError, parse_file

from .edition_template import (
    CLAIM_CODES,
    FEDERAL,
    METADATA,
    METADATA_KEYS,
    MISC,
    PROVINCIAL,
    PROVINCIAL_CONSTANTS,
    SHEETS,
    SHEETS_BY_NAME,
    STATUTORY,
    TEMPLATE_VERSION,
    SheetSpec,
)
from .jurisdictions import ALL_JURISDICTIONS, PROVINCES

JSON_MAX_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class RowError:
    sheet: str
    row: int | None
    field: str
    message: str
    code: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


# ---- cell converters (raise PydanticCustomError with a translated message) ---------------------


def _fail(code: str, message: str) -> PydanticCustomError:
    # The message is already translated and formatted: braces would be read as placeholders.
    return PydanticCustomError(code, message.replace("{", "(").replace("}", ")"))


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _to_decimal(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise _fail("payroll.parse.number", _("Enter a number, e.g. 1234.56."))
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        return Decimal(str(value))
    text = str(value).strip().replace("$", "").replace(" ", "").replace(" ", "")
    if "," in text:
        raise _fail(
            "payroll.parse.separator",
            _("Write %(value)s without a comma: a dot for decimals, no thousands separator.")
            % {"value": value},
        )
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise _fail(
            "payroll.parse.number",
            _("“%(value)s” isn't a number. Enter it like 1234.56.") % {"value": value},
        ) from None
    if not number.is_finite():
        raise _fail("payroll.parse.number", _("Enter a number, e.g. 1234.56."))
    return number


def _places(number: Decimal) -> int:
    exponent = number.normalize().as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def canonical(number: Decimal) -> Decimal:
    """``16452.000000`` → ``16452``, ``0.165000`` → ``0.165`` (no exponent notation)."""
    if number == number.to_integral_value():
        return number.quantize(Decimal(1))
    return number.normalize()


def _amount(value: Any) -> Decimal:
    number = _to_decimal(value)
    if number < 0:
        raise _fail("payroll.parse.negative", _("An amount can't be negative."))
    if _places(number) > 2:
        raise _fail(
            "payroll.parse.places",
            _("An amount has at most 2 decimals (%(value)s).") % {"value": value},
        )
    return number.quantize(Decimal("0.01"))


def _optional_amount(value: Any) -> Decimal | None:
    return None if _blank(value) else _amount(value)


def _rate(value: Any) -> Decimal:
    number = _to_decimal(value)
    if _places(number) > 6:
        raise _fail(
            "payroll.parse.places",
            _("A rate has at most 6 decimals (%(value)s).") % {"value": value},
        )
    if not Decimal(0) <= number <= Decimal(1):
        raise _fail(
            "payroll.parse.rate",
            _("A rate is a fraction from 0 to 1: write 5.95%% as 0.0595 (not %(value)s).")
            % {"value": value},
        )
    return canonical(number)


def _value(value: Any) -> Decimal:
    number = _to_decimal(value)
    if number < 0:
        raise _fail("payroll.parse.negative", _("A value can't be negative."))
    if _places(number) > 6:
        raise _fail(
            "payroll.parse.places",
            _("A value has at most 6 decimals (%(value)s).") % {"value": value},
        )
    return canonical(number)


def _integer(value: Any) -> int:
    if isinstance(value, bool):
        raise _fail("payroll.parse.integer", _("Enter a whole number."))
    number = _to_decimal(value)
    if number != number.to_integral_value():
        raise _fail(
            "payroll.parse.integer", _("Enter a whole number (%(value)s).") % {"value": value}
        )
    return int(number)


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _required_text(value: Any) -> str:
    text = _text(value)
    if not text:
        raise _fail("payroll.parse.required", _("This value is required."))
    return text


def _choice(choices: Iterable[str], label: Any) -> Callable[[Any], str]:
    allowed = tuple(choices)

    def convert(value: Any) -> str:
        text = _text(value).upper()
        if text not in allowed:
            raise _fail(
                "payroll.parse.choice",
                _("“%(value)s” isn't a valid %(what)s. Use one of: %(choices)s.")
                % {"value": _text(value), "what": label, "choices": ", ".join(allowed)},
            )
        return text

    return convert


def _code(value: Any) -> str:
    text = _text(value).lower()
    if not text or not (text[0].isalpha() and all(c.isalnum() or c == "_" for c in text)):
        raise _fail(
            "payroll.parse.code",
            _("“%(value)s” isn't a code: use lower-case letters, digits and _.")
            % {"value": _text(value)},
        )
    return text


def _date(value: Any) -> dt.date:
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    text = _text(value)[:10]
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise _fail(
            "payroll.parse.date",
            _("“%(value)s” isn't a date. Write it as YYYY-MM-DD.") % {"value": _text(value)},
        ) from None


Amount = Annotated[Decimal, BeforeValidator(_amount)]
OptionalAmount = Annotated[Decimal | None, BeforeValidator(_optional_amount)]
Rate = Annotated[Decimal, BeforeValidator(_rate)]
Value = Annotated[Decimal, BeforeValidator(_value)]
Integer = Annotated[int, BeforeValidator(_integer)]
Text = Annotated[str, BeforeValidator(_text)]
RequiredText = Annotated[str, BeforeValidator(_required_text)]
Code = Annotated[str, BeforeValidator(_code)]
_province = _choice(PROVINCES, gettext_lazy("province or territory"))
_jurisdiction = _choice(ALL_JURISDICTIONS, gettext_lazy("jurisdiction"))
Province = Annotated[str, BeforeValidator(_province)]
AnyJurisdiction = Annotated[str, BeforeValidator(_jurisdiction)]
Date = Annotated[dt.date, BeforeValidator(_date)]


def _plan(value: Any) -> str:
    from .edition_template import PLANS

    return _choice(PLANS, gettext_lazy("plan"))(value)


Plan = Annotated[str, BeforeValidator(_plan)]


class _Row(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Metadata(_Row):
    tax_year: Integer
    edition_name: RequiredText
    effective_from: Date
    source: RequiredText
    confirmation: RequiredText
    confirmed: Text = ""
    notes: Text = ""


class BracketRow(_Row):
    lower: Amount
    upper: OptionalAmount = None
    rate: Rate
    constant: Amount
    note: Text = ""


class ProvincialBracketRow(BracketRow):
    jurisdiction: Province


class ProvincialConstantRow(_Row):
    jurisdiction: Province
    code: Code
    value: Value
    note: Text = ""


class StatutoryRow(_Row):
    plan: Plan
    code: Code
    value: Value
    note: Text = ""


class MiscRow(_Row):
    code: Code
    value: Value
    note: Text = ""


class ClaimCodeRow(_Row):
    jurisdiction: AnyJurisdiction
    code: Integer
    claim_from: Amount
    claim_to: OptionalAmount = None
    tc: Amount
    note: Text = ""


ROW_MODELS: dict[str, type[_Row]] = {
    FEDERAL.name: BracketRow,
    PROVINCIAL.name: ProvincialBracketRow,
    PROVINCIAL_CONSTANTS.name: ProvincialConstantRow,
    STATUTORY.name: StatutoryRow,
    MISC.name: MiscRow,
    CLAIM_CODES.name: ClaimCodeRow,
}
#: Sheets a file may leave out (empty is fine for the semantic checks to judge).
OPTIONAL_SHEETS: frozenset[str] = frozenset({CLAIM_CODES.name})


@dataclass
class EditionDocument:
    """The rows of one edition file, typed; the row numbers are kept for the semantic report."""

    metadata: Metadata
    federal: list[BracketRow] = field(default_factory=list)
    provinces: list[ProvincialBracketRow] = field(default_factory=list)
    provincial_constants: list[ProvincialConstantRow] = field(default_factory=list)
    statutory: list[StatutoryRow] = field(default_factory=list)
    misc: list[MiscRow] = field(default_factory=list)
    claim_codes: list[ClaimCodeRow] = field(default_factory=list)
    #: sheet → the file's row number of each row, in order
    row_numbers: dict[str, list[int]] = field(default_factory=dict)

    def rows(self, sheet: str) -> list[Any]:
        rows: list[Any] = getattr(self, sheet)
        return rows

    def row_number(self, sheet: str, index: int) -> int:
        numbers = self.row_numbers.get(sheet, [])
        return numbers[index] if index < len(numbers) else index + 1

    def to_payload(self) -> dict[str, Any]:
        """JSON-ready form (decimals and dates as text) — stored on the edition."""
        payload: dict[str, Any] = {
            "template_version": TEMPLATE_VERSION,
            "metadata": self.metadata.model_dump(mode="json"),
        }
        for sheet in ROW_MODELS:
            payload[sheet] = [row.model_dump(mode="json") for row in self.rows(sheet)]
        return payload


@dataclass
class ParseResult:
    format: str
    document: EditionDocument | None
    errors: list[RowError]

    @property
    def ok(self) -> bool:
        return self.document is not None and not self.errors


# ---- entry point -----------------------------------------------------------------------------


def parse_edition(data: bytes, filename: str) -> ParseResult:
    stripped = data.lstrip()
    if stripped.startswith(b"{") or filename.lower().endswith(".json"):
        return _parse_json(data)
    try:
        parsed = parse_file(data, filename)
    except ImportFileError as error:
        message = error.messages[0] if error.messages else str(error)
        return ParseResult("", None, [RowError("", None, "", message, str(error.code))])
    if parsed.format == "xlsx":
        return _parse_tables(
            "xlsx",
            {
                sheet.name.strip().lower(): [
                    (row.number, row.as_dict(sheet.headers)) for row in sheet.rows
                ]
                for sheet in parsed.sheets
            },
            {sheet.name.strip().lower(): sheet.headers for sheet in parsed.sheets},
        )
    return _parse_csv(parsed.sheet.headers, [(r.number, r.cells) for r in parsed.sheet.rows])


def payload_to_document(payload: Mapping[str, Any]) -> EditionDocument:
    """The stored ``to_payload()`` form back to a document (it was valid when stored)."""
    result = _parse_mapping(payload)
    if result.document is None:
        raise ValueError(f"Stored payroll edition payload is invalid: {result.errors[:3]}")
    return result.document


# ---- formats ---------------------------------------------------------------------------------


def _parse_json(data: bytes) -> ParseResult:
    if len(data) > JSON_MAX_BYTES:
        return ParseResult(
            "json",
            None,
            [RowError("", None, "", _("The file is larger than 5 MB."), "payroll.parse.too_large")],
        )
    try:
        loaded = json.loads(data.decode("utf-8-sig"), parse_float=Decimal)
    except (UnicodeDecodeError, ValueError) as error:
        return ParseResult(
            "json",
            None,
            [
                RowError(
                    "",
                    None,
                    "",
                    _("The file isn't valid JSON: %(reason)s") % {"reason": str(error)[:200]},
                    "payroll.parse.json",
                )
            ],
        )
    if not isinstance(loaded, dict):
        return ParseResult(
            "json",
            None,
            [
                RowError(
                    "", None, "", _("The file must hold one JSON object."), "payroll.parse.json"
                )
            ],
        )
    result = _parse_mapping(loaded)
    result.format = "json"
    return result


def _parse_mapping(loaded: Mapping[str, Any]) -> ParseResult:
    errors: list[RowError] = []
    version = loaded.get("template_version", TEMPLATE_VERSION)
    if str(version) != TEMPLATE_VERSION:
        errors.append(
            RowError(
                "",
                None,
                "template_version",
                _("This file uses template version %(found)s; Numo9 reads version %(version)s.")
                % {"found": version, "version": TEMPLATE_VERSION},
                "payroll.parse.version",
            )
        )
    for key in loaded:
        if key != "template_version" and key not in SHEETS_BY_NAME:
            errors.append(_unknown_sheet(key))
    metadata_raw = loaded.get(METADATA.name)
    metadata: Metadata | None = None
    if not isinstance(metadata_raw, Mapping):
        errors.append(_missing_sheet(METADATA.name))
    else:
        metadata = _metadata_from(dict(metadata_raw), {}, errors)
    tables: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for sheet in SHEETS[1:]:
        raw = loaded.get(sheet.name)
        if raw is None:
            if sheet.name not in OPTIONAL_SHEETS:
                errors.append(_missing_sheet(sheet.name))
            tables[sheet.name] = []
            continue
        if not isinstance(raw, list) or not all(isinstance(item, Mapping) for item in raw):
            errors.append(
                RowError(
                    sheet.name,
                    None,
                    "",
                    _("%(sheet)s must be a list of row objects.") % {"sheet": sheet.name},
                    "payroll.parse.sheet_shape",
                )
            )
            tables[sheet.name] = []
            continue
        tables[sheet.name] = [(index + 1, dict(item)) for index, item in enumerate(raw)]
    return _build(metadata, tables, errors, "json")


def _parse_tables(
    fmt: str,
    sheets: Mapping[str, list[tuple[int, dict[str, str]]]],
    headers: Mapping[str, tuple[str, ...]],
) -> ParseResult:
    errors: list[RowError] = []
    metadata: Metadata | None = None
    if METADATA.name not in sheets:
        errors.append(_missing_sheet(METADATA.name))
    else:
        errors.extend(_check_headers(METADATA, headers[METADATA.name]))
        pairs: dict[str, Any] = {}
        numbers: dict[str, int] = {}
        for number, cells in sheets[METADATA.name]:
            key = (cells.get("key") or "").strip().lower()
            if not key:
                continue
            if key in pairs:
                errors.append(
                    RowError(
                        METADATA.name,
                        number,
                        "key",
                        _("%(key)s is listed twice.") % {"key": key},
                        "payroll.parse.duplicate_key",
                    )
                )
                continue
            value = cells.get("value", "")
            if not _blank(value):
                pairs[key] = value
            numbers[key] = number
        metadata = _metadata_from(pairs, numbers, errors)
    tables: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for sheet in SHEETS[1:]:
        if sheet.name not in sheets:
            if sheet.name not in OPTIONAL_SHEETS:
                errors.append(_missing_sheet(sheet.name))
            tables[sheet.name] = []
            continue
        errors.extend(_check_headers(sheet, headers[sheet.name]))
        tables[sheet.name] = [
            (number, {k.strip().lower(): v for k, v in cells.items()})
            for number, cells in sheets[sheet.name]
        ]
    return _build(metadata, tables, errors, fmt)


def _parse_csv(headers: tuple[str, ...], rows: list[tuple[int, tuple[str, ...]]]) -> ParseResult:
    names = tuple(h.strip().lower() for h in headers)
    if "sheet" not in names:
        return ParseResult(
            "csv",
            None,
            [
                RowError(
                    "",
                    None,
                    "sheet",
                    _("A CSV edition file needs a “sheet” column naming each row's sheet."),
                    "payroll.parse.csv_sheet_column",
                )
            ],
        )
    errors: list[RowError] = []
    known = {c for s in SHEETS for c in s.column_names} | {"sheet"}
    for name in names:
        if name not in known:
            errors.append(_unknown_column("", name))
    grouped: dict[str, list[tuple[int, dict[str, str]]]] = {}
    for number, cells in rows:
        record = dict(zip(names, cells, strict=True))
        sheet = record.pop("sheet", "").strip().lower()
        if sheet not in SHEETS_BY_NAME:
            errors.append(
                RowError(
                    "",
                    number,
                    "sheet",
                    _("“%(sheet)s” isn't a sheet of the template.") % {"sheet": sheet},
                    "payroll.parse.unknown_sheet",
                )
            )
            continue
        columns = SHEETS_BY_NAME[sheet].column_names
        grouped.setdefault(sheet, []).append((number, {c: record.get(c, "") for c in columns}))
    header_map = {sheet: SHEETS_BY_NAME[sheet].column_names for sheet in grouped}
    header_map.setdefault(METADATA.name, METADATA.column_names)
    grouped.setdefault(METADATA.name, [])
    result = _parse_tables("csv", grouped, header_map)
    result.errors[:0] = errors
    if errors:
        result.document = None
    return result


# ---- assembly --------------------------------------------------------------------------------


def _metadata_from(
    values: dict[str, Any], numbers: Mapping[str, int], errors: list[RowError]
) -> Metadata | None:
    for key in list(values):
        if key not in METADATA_KEYS:
            errors.append(
                RowError(
                    METADATA.name,
                    numbers.get(key),
                    key,
                    _("%(key)s isn't a metadata key of the template.") % {"key": key},
                    "payroll.parse.unknown_key",
                )
            )
            values.pop(key)
    try:
        return Metadata.model_validate(values)
    except PydanticValidationError as error:
        for problem in error.errors():
            name = str(problem["loc"][0]) if problem["loc"] else ""
            errors.append(RowError(METADATA.name, numbers.get(name), name, *_message_of(problem)))
        return None


def _build(
    metadata: Metadata | None,
    tables: Mapping[str, list[tuple[int, dict[str, Any]]]],
    errors: list[RowError],
    fmt: str,
) -> ParseResult:
    parsed: dict[str, list[Any]] = {}
    numbers: dict[str, list[int]] = {}
    for sheet, model in ROW_MODELS.items():
        parsed[sheet], numbers[sheet] = [], []
        for number, cells in tables.get(sheet, []):
            values = {k: v for k, v in cells.items() if not _blank(v)}
            if not values:
                continue
            try:
                parsed[sheet].append(model.model_validate(values))
                numbers[sheet].append(number)
            except PydanticValidationError as error:
                for problem in error.errors():
                    name = str(problem["loc"][0]) if problem["loc"] else ""
                    errors.append(RowError(sheet, number, name, *_message_of(problem)))
    if errors or metadata is None:
        return ParseResult(fmt, None, errors)
    document = EditionDocument(metadata=metadata, row_numbers=numbers, **parsed)
    return ParseResult(fmt, document, errors)


def _message_of(problem: Mapping[str, Any]) -> tuple[str, str]:
    kind = str(problem.get("type", ""))
    if kind.startswith("payroll."):
        return str(problem["msg"]), kind
    if kind == "missing":
        return _("This value is required."), "payroll.parse.required"
    if kind == "extra_forbidden":
        return _("This column isn't part of the sheet."), "payroll.parse.unknown_column"
    return str(problem.get("msg", "")), f"payroll.parse.{kind or 'invalid'}"


def _check_headers(sheet: SheetSpec, headers: Iterable[str]) -> list[RowError]:
    names = {h.strip().lower() for h in headers}
    problems = [
        _unknown_column(sheet.name, name)
        for name in sorted(names)
        if name not in sheet.column_names
    ]
    for column in sheet.columns:
        if column.required and column.name not in names:
            problems.append(
                RowError(
                    sheet.name,
                    None,
                    column.name,
                    _("The sheet %(sheet)s has no %(column)s column.")
                    % {"sheet": sheet.name, "column": column.name},
                    "payroll.parse.missing_column",
                )
            )
    return problems


def _unknown_column(sheet: str, name: str) -> RowError:
    return RowError(
        sheet,
        None,
        name,
        _("“%(column)s” isn't a column of the template.") % {"column": name},
        "payroll.parse.unknown_column",
    )


def _missing_sheet(name: str) -> RowError:
    return RowError(
        name,
        None,
        "",
        _("The file has no %(sheet)s sheet.") % {"sheet": name},
        "payroll.parse.missing_sheet",
    )


def _unknown_sheet(name: str) -> RowError:
    return RowError(
        "",
        None,
        name,
        _("“%(sheet)s” isn't a sheet of the template.") % {"sheet": name},
        "payroll.parse.unknown_sheet",
    )
