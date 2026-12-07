"""Row schemas of the Xero exports (T-01-T13): Pydantic models with Decimal amounts, required
fields, dates read in the file's format and Xero's words normalised.

``parse_row(export_type, values, date_format)`` takes one row as ``{field key: cell text}`` (the
file's confirmed column mapping applied, T-01-T12) and returns a ``RowOutcome``:

- ``ok`` — ``parsed`` holds the row's values as JSON (amounts as strings with their decimals,
  dates ISO, enums normalised: ``"Tax Exclusive"`` / ``"Exclusive"`` → ``exclusive``, ``"No
  Tax"`` → ``no_tax``, ``"Current Asset"`` → ``current_asset``…);
- ``warning`` — parsed, with messages the review shows (a zero-amount journal line, an email
  that doesn't look like one…);
- ``rejected`` — field-level messages ``{field, code, message}``: a required field empty, an
  amount or date that can't be read, a value outside Xero's list;
- ``skipped`` — rows that are not data: a report's section, opening, total and closing rows,
  voided or deleted documents (reported, never imported).

Amounts (``Money``) are read like trial balances (``1,234.56``, ``(12.34)``, ``$``, ``CR``) with
two decimals at most (C-05 ``parse_amount``); quantities, unit prices and rates (``Number``) may
have more.
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any, ClassVar

from django.utils.translation import gettext as _
from pydantic import BaseModel, BeforeValidator, ConfigDict, ValidationError, ValidationInfo
from pydantic_core import PydanticCustomError

from numo9.conversion.tb_import import parse_amount

from .dates import DMY, parse_date
from .models import ExportType as T
from .models import RowStatus

ZERO = Decimal("0")

# ---- value readers ------------------------------------------------------------------------------


def _text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _blank_none(value: Any) -> Any:
    text = _text(value)
    return text or None


def _required(value: Any) -> str:
    text = _text(value)
    if not text:
        raise PydanticCustomError("missing", "required")
    return text


def _money(value: Any) -> Decimal | None:
    text = _text(value)
    if not text:
        return None
    amount = parse_amount(text)
    if amount is None:
        raise PydanticCustomError("invalid_amount", "invalid amount")
    return amount


_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")


def _number(value: Any) -> Decimal | None:
    text = _text(value).replace(",", "").replace("%", "").replace("$", "").replace(" ", "")
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()")
    if not _NUMBER.match(text):
        raise PydanticCustomError("invalid_number", "invalid number")
    try:
        number = Decimal(text)
    except InvalidOperation:
        raise PydanticCustomError("invalid_number", "invalid number") from None
    return -number if negative else number


def _date(value: Any, info: ValidationInfo) -> dt.date | None:
    text = _text(value)
    if not text:
        return None
    fmt = (info.context or {}).get("date_format") or DMY
    found = parse_date(text, fmt)
    if found is None:
        raise PydanticCustomError("invalid_date", "invalid date")
    return found


def _choice(table: Mapping[str, str]) -> Callable[[Any], str | None]:
    def read(value: Any) -> str | None:
        text = re.sub(r"[^a-z0-9]+", "", _text(value).casefold())
        if not text:
            return None
        if text not in table:
            raise PydanticCustomError("invalid_choice", "not one of the expected values")
        return table[text]

    return read


def _flag(value: Any) -> bool | None:
    text = _text(value).casefold()
    if not text:
        return None
    if text in ("yes", "y", "true", "1", "oui"):
        return True
    if text in ("no", "n", "false", "0", "non"):
        return False
    raise PydanticCustomError("invalid_choice", "not yes or no")


def _key(words: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", words.casefold())


def _table(pairs: Mapping[str, tuple[str, ...]]) -> dict[str, str]:
    return {_key(word): value for value, words in pairs.items() for word in (value, *words)}


Text = Annotated[str | None, BeforeValidator(_blank_none)]
Required = Annotated[str, BeforeValidator(_required)]
Money = Annotated[Decimal | None, BeforeValidator(_money)]
Number = Annotated[Decimal | None, BeforeValidator(_number)]
Date = Annotated[dt.date | None, BeforeValidator(_date)]
Flag = Annotated[bool | None, BeforeValidator(_flag)]

#: Xero account types (teardown §5.4 "Add New Account") and system types seen in exports.
XERO_ACCOUNT_TYPES = _table(
    {
        "bank": ("Bank",),
        "current_asset": ("Current Asset", "CURRENT"),
        "fixed_asset": ("Fixed Asset", "FIXED"),
        "inventory": ("Inventory",),
        "non_current_asset": ("Non-current Asset", "NONCURRENT", "Non Current Asset"),
        "prepayment": ("Prepayment",),
        "equity": ("Equity",),
        "depreciation": ("Depreciation",),
        "direct_costs": ("Direct Costs", "DIRECTCOSTS"),
        "expense": ("Expense", "Expenses"),
        "overhead": ("Overhead", "Overheads"),
        "current_liability": ("Current Liability", "CURRLIAB"),
        "liability": ("Liability",),
        "non_current_liability": ("Non-current Liability", "TERMLIAB", "Non Current Liability"),
        "other_income": ("Other Income", "OTHERINCOME"),
        "revenue": ("Revenue",),
        "sales": ("Sales",),
    }
)
AMOUNTS_ARE = _table(
    {
        "exclusive": ("Tax Exclusive", "Exclusive"),
        "inclusive": ("Tax Inclusive", "Inclusive"),
        "no_tax": ("No Tax", "NoTax", "None"),
    }
)
STATUS = _table({"active": ("ACTIVE",), "archived": ("ARCHIVED", "Archive")})
DOCUMENT_STATUS = _table(
    {
        "draft": ("DRAFT",),
        "submitted": ("SUBMITTED", "Awaiting Approval"),
        "authorised": ("AUTHORISED", "Authorized", "Awaiting Payment"),
        "paid": ("PAID",),
        "voided": ("VOIDED", "Void"),
        "deleted": ("DELETED",),
    }
)
DOCUMENT_TYPE = _table(
    {
        "invoice": ("Sales invoice", "Invoice", "ACCREC", "Bill", "ACCPAY"),
        "credit_note": (
            "Sales credit note",
            "Credit note",
            "Supplier credit note",
            "ACCRECCREDIT",
            "ACCPAYCREDIT",
        ),
    }
)
JOURNAL_STATUS = _table({"posted": ("POSTED",), "draft": ("DRAFT",), "voided": ("VOIDED",)})
ASSET_STATUS = _table(
    {"draft": ("Draft",), "registered": ("Registered",), "disposed": ("Disposed", "Sold")}
)
DEPRECIATION_METHOD = _table(
    {
        "straight_line": ("StraightLine", "Straight Line"),
        "diminishing_100": ("DiminishingValue100", "Diminishing value 100%"),
        "diminishing_150": ("DiminishingValue150", "Diminishing value 150%"),
        "diminishing_200": ("DiminishingValue200", "Diminishing value 200%"),
        "full_depreciation": ("FullDepreciation", "Full depreciation"),
        "none": ("NoDepreciation", "No depreciation"),
    }
)

# ---- schemas ------------------------------------------------------------------------------------


class XeroRow(BaseModel):
    model_config = ConfigDict(extra="ignore", str_max_length=4000)
    #: Fields whose emptiness makes the row a report's section / total row (skipped).
    data_fields: ClassVar[tuple[str, ...]] = ()


class AccountRow(XeroRow):
    code: Required
    name: Required
    type: Annotated[str, BeforeValidator(_choice(XERO_ACCOUNT_TYPES))]
    tax_code: Text = None
    description: Text = None
    balance: Money = None
    status: Annotated[str | None, BeforeValidator(_choice(STATUS))] = None
    account_id: Text = None


class ContactRow(XeroRow):
    name: Required
    contact_id: Text = None
    account_number: Text = None
    email: Text = None
    first_name: Text = None
    last_name: Text = None
    attention: Text = None
    address_line1: Text = None
    address_line2: Text = None
    city: Text = None
    region: Text = None
    postal_code: Text = None
    country: Text = None
    phone: Text = None
    tax_number: Text = None
    currency: Text = None
    status: Annotated[str | None, BeforeValidator(_choice(STATUS))] = None
    person1_first_name: Text = None
    person1_last_name: Text = None
    person1_email: Text = None


class ItemRow(XeroRow):
    code: Required
    name: Text = None
    quantity: Number = None
    purchase_description: Text = None
    purchase_price: Number = None
    purchase_account: Text = None
    purchase_tax: Text = None
    sales_description: Text = None
    sales_price: Number = None
    sales_account: Text = None
    sales_tax: Text = None
    inventory_account: Text = None
    cogs_account: Text = None
    total_value: Money = None
    status: Annotated[str | None, BeforeValidator(_choice(STATUS))] = None


class DocumentLineRow(XeroRow):
    contact_name: Required
    number: Required
    date: Annotated[dt.date, BeforeValidator(_date)]
    unit_amount: Annotated[Decimal, BeforeValidator(_number)]
    reference: Text = None
    due_date: Date = None
    total: Money = None
    item_code: Text = None
    description: Text = None
    quantity: Number = None
    discount: Number = None
    account_code: Text = None
    tax_type: Text = None
    tax_amount: Money = None
    tracking_name1: Text = None
    tracking_option1: Text = None
    tracking_name2: Text = None
    tracking_option2: Text = None
    currency: Text = None
    document_type: Annotated[str | None, BeforeValidator(_choice(DOCUMENT_TYPE))] = None
    status: Annotated[str | None, BeforeValidator(_choice(DOCUMENT_STATUS))] = None
    amounts_are: Annotated[str | None, BeforeValidator(_choice(AMOUNTS_ARE))] = None
    document_id: Text = None
    contact_id: Text = None
    email: Text = None


class JournalLineRow(XeroRow):
    narration: Required
    date: Annotated[dt.date, BeforeValidator(_date)]
    account_code: Required
    amount: Annotated[Decimal, BeforeValidator(_money)]
    description: Text = None
    tax_rate: Text = None
    tracking_name1: Text = None
    tracking_option1: Text = None
    journal_number: Text = None
    status: Annotated[str | None, BeforeValidator(_choice(JOURNAL_STATUS))] = None
    posted_by: Text = None
    posted_on: Date = None
    journal_id: Text = None


class AccountTransactionRow(XeroRow):
    data_fields = ("source",)
    date: Annotated[dt.date, BeforeValidator(_date)]
    source: Required
    description: Text = None
    reference: Text = None
    debit: Money = None
    credit: Money = None
    running_balance: Money = None
    gross: Money = None
    tax: Money = None
    net: Money = None
    account_code: Text = None
    account: Text = None
    contact: Text = None


class FixedAssetRow(XeroRow):
    name: Required
    number: Required
    purchase_date: Date = None
    purchase_price: Money = None
    asset_type: Text = None
    description: Text = None
    serial_number: Text = None
    depreciation_start: Date = None
    method: Annotated[str | None, BeforeValidator(_choice(DEPRECIATION_METHOD))] = None
    averaging: Text = None
    rate: Number = None
    effective_life: Number = None
    residual_value: Money = None
    opening_accumulated: Money = None
    account_code: Text = None
    accumulated_account: Text = None
    expense_account: Text = None
    status: Annotated[str | None, BeforeValidator(_choice(ASSET_STATUS))] = None


class TrialBalanceRow(XeroRow):
    data_fields = ("debit", "credit")
    account: Required
    account_code: Text = None
    account_type: Text = None
    debit: Money = None
    credit: Money = None


class AgedRow(XeroRow):
    data_fields = ("date", "due_date")
    date: Annotated[dt.date, BeforeValidator(_date)]
    transaction: Required
    total: Annotated[Decimal, BeforeValidator(_money)]
    due_date: Date = None
    contact: Text = None
    reference: Text = None
    current: Money = None
    under_1_month: Money = None
    month_1: Money = None
    month_2: Money = None
    month_3: Money = None
    older: Money = None


class TaxRateRow(XeroRow):
    name: Required
    total_rate: Annotated[Decimal, BeforeValidator(_number)]
    component1: Text = None
    component1_rate: Number = None
    component1_non_recoverable: Flag = None
    component2: Text = None
    component2_rate: Number = None
    component2_non_recoverable: Flag = None
    accounts_using: Number = None
    on_tax_return: Flag = None


class PayrollYtdRow(XeroRow):
    """The client's payroll export (T-01-T43): one row per employee, year-to-date amounts."""

    employee: Required
    employee_number: Text = None
    email: Text = None
    tax_year: Number = None
    gross: Money = None
    pensionable: Money = None
    insurable: Money = None
    qpip_insurable: Money = None
    taxable_federal: Money = None
    taxable_provincial: Money = None
    cpp: Money = None
    cpp2: Money = None
    qpp: Money = None
    qpp2: Money = None
    ei: Money = None
    qpip: Money = None
    cpp_employer: Money = None
    cpp2_employer: Money = None
    qpp_employer: Money = None
    qpp2_employer: Money = None
    ei_employer: Money = None
    qpip_employer: Money = None
    federal_tax: Money = None
    provincial_tax: Money = None


SCHEMAS: dict[str, type[XeroRow]] = {
    T.CHART_OF_ACCOUNTS: AccountRow,
    T.CONTACTS: ContactRow,
    T.ITEMS: ItemRow,
    T.SALES_INVOICES: DocumentLineRow,
    T.BILLS: DocumentLineRow,
    T.MANUAL_JOURNALS: JournalLineRow,
    T.ACCOUNT_TRANSACTIONS: AccountTransactionRow,
    T.FIXED_ASSETS: FixedAssetRow,
    T.TRIAL_BALANCE: TrialBalanceRow,
    T.AGED_RECEIVABLES: AgedRow,
    T.AGED_PAYABLES: AgedRow,
    T.TAX_RATES: TaxRateRow,
    T.PAYROLL_YTD: PayrollYtdRow,
}

# ---- outcome ------------------------------------------------------------------------------------


@dataclass
class RowOutcome:
    status: str
    parsed: dict[str, Any] = field(default_factory=dict)
    messages: list[dict[str, str]] = field(default_factory=list)


def _message(code: str, field_name: str) -> str:
    texts = {
        "missing": _("%(field)s is required."),
        "invalid_amount": _("%(field)s isn't an amount (at most two decimals)."),
        "invalid_number": _("%(field)s isn't a number."),
        "invalid_date": _("%(field)s isn't a date in this file's date format."),
        "invalid_choice": _("%(field)s isn't one of the values Xero uses."),
    }
    return texts.get(code, _("%(field)s can't be read.")) % {"field": field_name}


def _json(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dt.date):
        return value.isoformat()
    return value


def _label(export_type: str, key: str) -> str:
    from .signatures import BY_TYPE

    signature = BY_TYPE.get(export_type)
    try:
        return str(signature.field(key).label) if signature else key
    except StopIteration:
        return key


def is_summary_row(export_type: str, values: Mapping[str, str]) -> bool:
    """A report's section, opening, total or closing row (no data in its data fields)."""
    schema = SCHEMAS[export_type]
    if export_type == T.TRIAL_BALANCE and _text(values.get("account")).casefold() == "total":
        return True
    if export_type in (T.AGED_RECEIVABLES, T.AGED_PAYABLES):
        first = _text(values.get("contact")) or _text(values.get("date"))
        if first.casefold() == "total":
            return True
    return bool(schema.data_fields) and not any(_text(values.get(k)) for k in schema.data_fields)


def parse_row(export_type: str, values: Mapping[str, str], date_format: str = DMY) -> RowOutcome:
    schema = SCHEMAS[export_type]
    if is_summary_row(export_type, values):
        return RowOutcome(
            RowStatus.SKIPPED,
            messages=[
                {
                    "field": "",
                    "code": "xero_import.row.summary",
                    "message": _("A heading, total or balance line of the report: not imported."),
                }
            ],
        )
    data = {key: value for key, value in values.items() if key}
    try:
        row = schema.model_validate(data, context={"date_format": date_format})
    except ValidationError as error:
        messages = []
        for problem in error.errors():
            key = str(problem["loc"][0]) if problem["loc"] else ""
            code = problem["type"]
            if code in ("missing", "string_type") or (
                code not in ("invalid_amount", "invalid_number", "invalid_date", "invalid_choice")
                and not _text(values.get(key))
            ):
                code = "missing"
            messages.append(
                {
                    "field": key,
                    "code": f"xero_import.row.{code}",
                    "message": _message(code, _label(export_type, key)),
                }
            )
        return RowOutcome(RowStatus.REJECTED, messages=messages)
    parsed = {key: _json(value) for key, value in row.model_dump().items() if value is not None}
    outcome = RowOutcome(RowStatus.OK, parsed)
    _warn(export_type, row, outcome)
    return outcome


def _warn(export_type: str, row: XeroRow, outcome: RowOutcome) -> None:
    def warn(key: str, code: str, message: str, *, skip: bool = False) -> None:
        outcome.messages.append(
            {"field": key, "code": f"xero_import.row.{code}", "message": message}
        )
        outcome.status = (
            RowStatus.SKIPPED
            if skip
            else (outcome.status if outcome.status == RowStatus.SKIPPED else RowStatus.WARNING)
        )

    if isinstance(row, DocumentLineRow) and row.status in ("voided", "deleted"):
        warn(
            "status",
            "voided",
            _("Voided or deleted in Xero: listed in the report, not imported."),
            skip=True,
        )
    if isinstance(row, JournalLineRow) and row.status == "voided":
        warn("status", "voided", _("Voided in Xero: not imported."), skip=True)
    if isinstance(row, JournalLineRow) and row.amount == ZERO:
        warn("amount", "zero", _("A zero-amount line: kept, but check it."))
    if isinstance(row, ContactRow) and row.email and "@" not in row.email:
        warn("email", "email", _("The email doesn't look like an address: check it."))
    if isinstance(row, DocumentLineRow) and row.quantity is not None and row.quantity == ZERO:
        warn("quantity", "zero", _("A line with quantity 0: kept, but check it."))
