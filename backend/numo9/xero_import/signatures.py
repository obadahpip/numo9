"""Export-type detector: header signatures of the Xero exports (T-01-T10).

Each export type lists its **fields** — a stable key, the label people read and the headers that
mean it (Xero's own header first, ``*`` marks dropped; English variants after). A file's headers
are compared in a normalised form (case, accents, spaces, punctuation and the ``*`` of Xero's
required columns aside; ``<`` read as "under" so "< 1 Month" never equals "1 Month").

A **signature** says which fields must be present (``required``), which support the type
(``supporting``) and which rule it out (``excluding`` — a manual journal has no invoice number).
``detect_type(headers, titles, sample)`` scores every type:

    score = (required found + supporting found) / (required + supporting)

with 0 when a required field is missing or an excluding one is present. The best type wins;
ties between look-alike exports are settled by the report title ("Aged Receivables Detail" vs
"Aged Payables Detail") or the values of the ``Type`` column ("Sales invoice" vs "Bill"). No
type above ``MIN_SCORE`` → ``unknown`` with the closest types as suggestions (best first, by the
share of their fields found), so the person can choose and map the columns (T-01-T12).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

from numo9.imports.mapping import normalise

from .models import ExportType as T

MIN_SCORE = 0.5


@dataclass(frozen=True)
class XeroField:
    key: str
    label: Promise | str
    names: tuple[str, ...]
    required: bool = False


@dataclass(frozen=True)
class Signature:
    export_type: str
    fields: tuple[XeroField, ...]
    supporting: tuple[str, ...] = ()
    excluding: tuple[str, ...] = ()

    @property
    def required(self) -> tuple[str, ...]:
        return tuple(f.key for f in self.fields if f.required)

    def field(self, key: str) -> XeroField:
        return next(f for f in self.fields if f.key == key)


def F(key: str, label: Promise | str, *names: str, required: bool = False) -> XeroField:
    return XeroField(key, label, names, required)


_ADDRESS = (
    F("email", _("Email"), "EmailAddress", "Email"),
    F("address_line1", _("Address line 1"), "POAddressLine1", "AddressLine1"),
    F("address_line2", _("Address line 2"), "POAddressLine2", "AddressLine2"),
    F("city", _("City"), "POCity", "City"),
    F("region", _("Province or state"), "PORegion", "Region", "Province"),
    F("postal_code", _("Postal code"), "POPostalCode", "PostalCode"),
    F("country", _("Country"), "POCountry", "Country"),
)

_DOCUMENT = (
    F("contact_name", _("Contact name"), "*ContactName", "ContactName", "Contact", required=True),
    *_ADDRESS,
    F("number", _("Number"), "*InvoiceNumber", "InvoiceNumber", "Number", required=True),
    F("reference", _("Reference"), "Reference"),
    F("date", _("Date"), "*InvoiceDate", "InvoiceDate", required=True),
    F("due_date", _("Due date"), "*DueDate", "DueDate"),
    F("total", _("Total"), "Total"),
    F("item_code", _("Item code"), "InventoryItemCode", "ItemCode"),
    F("description", _("Description"), "*Description", "Description"),
    F("quantity", _("Quantity"), "*Quantity", "Quantity"),
    F("unit_amount", _("Unit price"), "*UnitAmount", "UnitAmount", required=True),
    F("discount", _("Discount"), "Discount"),
    F("account_code", _("Account code"), "*AccountCode", "AccountCode"),
    F("tax_type", _("Tax rate"), "*TaxType", "TaxType", "TaxRate"),
    F("tax_amount", _("Tax amount"), "TaxAmount"),
    F("tracking_name1", _("Tracking category 1"), "TrackingName1"),
    F("tracking_option1", _("Tracking option 1"), "TrackingOption1"),
    F("tracking_name2", _("Tracking category 2"), "TrackingName2"),
    F("tracking_option2", _("Tracking option 2"), "TrackingOption2"),
    F("currency", _("Currency"), "Currency"),
    F("document_type", _("Type"), "Type"),
    F("status", _("Status"), "Status"),
    F("amounts_are", _("Amounts are"), "LineAmountTypes", "AmountsAre"),
    F("document_id", _("Xero document ID"), "InvoiceID", "CreditNoteID"),
    F("contact_id", _("Xero contact ID"), "ContactID"),
)

_AGED = (
    F("contact", _("Contact"), "Contact", "ContactName"),
    F("date", _("Date"), "Date", "Invoice Date", required=True),
    F("transaction", _("Transaction"), "Transaction", "Invoice Number", required=True),
    F("reference", _("Reference"), "Reference"),
    F("due_date", _("Due date"), "Due Date", required=True),
    F("current", _("Current"), "Current"),
    F("under_1_month", _("Under 1 month"), "< 1 Month", "Less than 1 month"),
    F("month_1", _("1 month"), "1 Month"),
    F("month_2", _("2 months"), "2 Months"),
    F("month_3", _("3 months"), "3 Months"),
    F("older", _("Older"), "Older"),
    F("total", _("Total"), "Total", required=True),
)

SIGNATURES: tuple[Signature, ...] = (
    Signature(
        T.CHART_OF_ACCOUNTS,
        (
            F("code", _("Code"), "*Code", "Code", "Account Code", required=True),
            F("name", _("Name"), "*Name", "Name", "Account Name", required=True),
            F("type", _("Type"), "*Type", "Type", "Account Type", required=True),
            F("tax_code", _("Tax code"), "*Tax Code", "Tax Code", "Tax Rate"),
            F("description", _("Description"), "Description"),
            F("dashboard", _("Dashboard"), "Dashboard"),
            F("expense_claims", _("Expense claims"), "Expense Claims"),
            F("enable_payments", _("Enable payments"), "Enable Payments"),
            F("balance", _("Balance"), "Balance", "YTD"),
            F("status", _("Status"), "Status"),
            F("account_id", _("Xero account ID"), "AccountID"),
        ),
        supporting=("tax_code", "dashboard", "expense_claims", "enable_payments"),
        excluding=("Debit", "Credit", "Debit - YTD", "Credit - YTD", "Source"),
    ),
    Signature(
        T.CONTACTS,
        (
            F("name", _("Contact name"), "*ContactName", "ContactName", required=True),
            F("contact_id", _("Xero contact ID"), "ContactID"),
            F("account_number", _("Account number"), "AccountNumber"),
            *_ADDRESS,
            F("first_name", _("First name"), "FirstName"),
            F("last_name", _("Last name"), "LastName"),
            F("attention", _("Attention"), "POAttentionTo"),
            F("phone", _("Phone"), "PhoneNumber", "Phone"),
            F("tax_number", _("Tax number"), "TaxNumber"),
            F("currency", _("Currency"), "DefaultCurrency"),
            F("status", _("Status"), "ContactStatus"),
            F("person1_first_name", _("Person 1 first name"), "Person1FirstName"),
            F("person1_last_name", _("Person 1 last name"), "Person1LastName"),
            F("person1_email", _("Person 1 email"), "Person1Email"),
        ),
        supporting=("contact_id", "email", "first_name", "last_name", "tax_number", "city"),
        excluding=("*InvoiceNumber", "InvoiceNumber", "*UnitAmount", "UnitAmount"),
    ),
    Signature(
        T.ITEMS,
        (
            F("code", _("Item code"), "*ItemCode", "ItemCode", required=True),
            F("name", _("Item name"), "ItemName"),
            F("quantity", _("Quantity on hand"), "Quantity", "QuantityOnHand"),
            F("purchase_description", _("Purchase description"), "PurchasesDescription"),
            F("purchase_price", _("Purchase price"), "PurchasesUnitPrice"),
            F("purchase_account", _("Purchase account"), "PurchasesAccount"),
            F("purchase_tax", _("Purchase tax rate"), "PurchasesTaxRate"),
            F("sales_description", _("Sales description"), "SalesDescription"),
            F("sales_price", _("Sale price"), "SalesUnitPrice"),
            F("sales_account", _("Sales account"), "SalesAccount"),
            F("sales_tax", _("Sales tax rate"), "SalesTaxRate"),
            F("inventory_account", _("Inventory asset account"), "InventoryAssetAccount"),
            F("cogs_account", _("Cost of goods sold account"), "CostOfGoodsSoldAccount"),
            F("total_value", _("Total value"), "TotalValue"),
            F("status", _("Status"), "Status"),
        ),
        supporting=("name", "purchase_price", "sales_price", "sales_account"),
        excluding=("*InvoiceNumber", "InvoiceNumber"),
    ),
    Signature(
        T.SALES_INVOICES,
        (*_DOCUMENT, F("branding_theme", _("Branding theme"), "BrandingTheme")),
        supporting=("branding_theme", "account_code", "tax_type", "due_date", "description"),
    ),
    Signature(
        T.BILLS,
        _DOCUMENT,
        supporting=("account_code", "tax_type", "due_date", "description"),
        excluding=("BrandingTheme",),
    ),
    Signature(
        T.MANUAL_JOURNALS,
        (
            F("narration", _("Narration"), "*Narration", "Narration", required=True),
            F("date", _("Date"), "*Date", "Date", required=True),
            F("description", _("Description"), "Description"),
            F("account_code", _("Account code"), "*AccountCode", "AccountCode", required=True),
            F("tax_rate", _("Tax rate"), "*TaxRate", "TaxRate", "TaxType"),
            F("amount", _("Amount"), "*Amount", "Amount", required=True),
            F("tracking_name1", _("Tracking category 1"), "TrackingName1"),
            F("tracking_option1", _("Tracking option 1"), "TrackingOption1"),
            F("tracking_name2", _("Tracking category 2"), "TrackingName2"),
            F("tracking_option2", _("Tracking option 2"), "TrackingOption2"),
            F("journal_number", _("Journal number"), "JournalNumber"),
            F("status", _("Status"), "Status"),
            F("posted_by", _("Posted by"), "PostedBy"),
            F("posted_on", _("Posted on"), "PostedOn"),
            F("journal_id", _("Xero journal ID"), "ManualJournalID", "JournalID"),
        ),
        supporting=("description", "tax_rate"),
        excluding=("*InvoiceNumber", "InvoiceNumber", "Source"),
    ),
    Signature(
        T.ACCOUNT_TRANSACTIONS,
        (
            F("date", _("Date"), "Date", required=True),
            F("source", _("Source"), "Source", required=True),
            F("description", _("Description"), "Description"),
            F("reference", _("Reference"), "Reference"),
            F("debit", _("Debit"), "Debit", "Debit (CAD)", required=True),
            F("credit", _("Credit"), "Credit", "Credit (CAD)", required=True),
            F("running_balance", _("Running balance"), "Running Balance"),
            F("gross", _("Gross"), "Gross"),
            F("tax", _("Tax"), "Tax", "GST", "Sales Tax"),
            F("net", _("Net"), "Net"),
            F("account_code", _("Account code"), "Account Code"),
            F("account", _("Account"), "Account"),
            F("contact", _("Contact"), "Contact"),
        ),
        supporting=("running_balance", "gross", "net", "account_code", "reference"),
        excluding=("*Narration", "Narration"),
    ),
    Signature(
        T.FIXED_ASSETS,
        (
            F("name", _("Asset name"), "*AssetName", "AssetName", required=True),
            F("number", _("Asset number"), "*AssetNumber", "AssetNumber", required=True),
            F("purchase_date", _("Purchase date"), "PurchaseDate"),
            F("purchase_price", _("Purchase price"), "PurchasePrice"),
            F("asset_type", _("Asset type"), "AssetType"),
            F("description", _("Description"), "Description"),
            F("serial_number", _("Serial number"), "SerialNumber"),
            F("depreciation_start", _("Depreciation start date"), "Book_DepreciationStartDate"),
            F("method", _("Depreciation method"), "Book_DepreciationMethod"),
            F("averaging", _("Averaging method"), "Book_AveragingMethod"),
            F("rate", _("Rate"), "Book_Rate"),
            F("effective_life", _("Effective life"), "Book_EffectiveLife"),
            F("residual_value", _("Residual value"), "Book_ResidualValue"),
            F(
                "opening_accumulated",
                _("Opening accumulated depreciation"),
                "Book_OpeningBookAccumulatedDepreciation",
            ),
            F("account_code", _("Asset account"), "AccountCode"),
            F(
                "accumulated_account",
                _("Accumulated depreciation account"),
                "AccumulatedDepreciationAccountCode",
            ),
            F(
                "expense_account",
                _("Depreciation expense account"),
                "DepreciationExpenseAccountCode",
            ),
            F("status", _("Status"), "Status"),
        ),
        supporting=("purchase_date", "purchase_price", "method", "account_code"),
    ),
    Signature(
        T.TRIAL_BALANCE,
        (
            F("account_code", _("Account code"), "Account Code", "Code"),
            F("account", _("Account"), "Account", required=True),
            F("account_type", _("Account type"), "Account Type"),
            F("debit", _("Debit"), "Debit - YTD", "YTD Debit", "Debit", required=True),
            F("credit", _("Credit"), "Credit - YTD", "YTD Credit", "Credit", required=True),
        ),
        supporting=("account_code", "account_type"),
        excluding=("Date", "Source", "Running Balance"),
    ),
    Signature(T.AGED_RECEIVABLES, _AGED, supporting=("current", "older", "under_1_month")),
    Signature(T.AGED_PAYABLES, _AGED, supporting=("current", "older", "under_1_month")),
    Signature(
        T.TAX_RATES,
        (
            F("name", _("Tax rate name"), "Tax Rate Name", "Tax Rate", required=True),
            F("total_rate", _("Total rate"), "Total Rate", "Effective Tax Rate", required=True),
            F("component1", _("Component 1"), "Component 1"),
            F("component1_rate", _("Component 1 rate"), "Component 1 Rate"),
            F(
                "component1_non_recoverable",
                _("Component 1 non-recoverable"),
                "Component 1 Non-recoverable",
            ),
            F("component2", _("Component 2"), "Component 2"),
            F("component2_rate", _("Component 2 rate"), "Component 2 Rate"),
            F(
                "component2_non_recoverable",
                _("Component 2 non-recoverable"),
                "Component 2 Non-recoverable",
            ),
            F("accounts_using", _("Accounts using"), "Accounts Using"),
            F("on_tax_return", _("On tax return"), "On Tax Return"),
        ),
        supporting=("component1", "component1_rate"),
    ),
    Signature(
        T.PAYROLL_YTD,
        (
            F("employee", _("Employee"), "Employee", "Employee Name", "Name", required=True),
            F("employee_number", _("Employee number"), "Employee Number", "Employee ID"),
            F("email", _("Email"), "Email", "Email Address"),
            F("tax_year", _("Tax year"), "Tax Year", "Year"),
            F(
                "gross",
                _("Gross pay (box 14)"),
                "Gross",
                "Gross Pay",
                "Box 14",
                "Employment Income",
            ),
            F("pensionable", _("Pensionable earnings (box 26)"), "Pensionable", "Box 26"),
            F("insurable", _("Insurable earnings (box 24)"), "Insurable", "Box 24"),
            F("qpip_insurable", _("QPIP insurable earnings (box 56)"), "QPIP Insurable", "Box 56"),
            F("taxable_federal", _("Taxable income (federal)"), "Taxable Federal"),
            F("taxable_provincial", _("Taxable income (provincial)"), "Taxable Provincial"),
            F("cpp", _("CPP (box 16)"), "CPP", "Box 16", "CPP Employee", required=True),
            F("cpp2", _("CPP2 (box 16A)"), "CPP2", "Box 16A"),
            F("qpp", _("QPP (box 17)"), "QPP", "Box 17"),
            F("qpp2", _("QPP2 (box 17A)"), "QPP2", "Box 17A"),
            F("ei", _("EI (box 18)"), "EI", "Box 18", "EI Employee", required=True),
            F("qpip", _("QPIP (box 55)"), "QPIP", "Box 55"),
            F("cpp_employer", _("CPP employer"), "CPP Employer"),
            F("cpp2_employer", _("CPP2 employer"), "CPP2 Employer"),
            F("qpp_employer", _("QPP employer"), "QPP Employer"),
            F("qpp2_employer", _("QPP2 employer"), "QPP2 Employer"),
            F("ei_employer", _("EI employer"), "EI Employer"),
            F("qpip_employer", _("QPIP employer"), "QPIP Employer"),
            F("federal_tax", _("Income tax (box 22)"), "Income Tax", "Box 22", "Federal Tax"),
            F("provincial_tax", _("Provincial income tax"), "Provincial Tax", "Quebec Tax"),
        ),
        supporting=("gross", "pensionable", "insurable", "federal_tax"),
    ),
)

BY_TYPE: dict[str, Signature] = {s.export_type: s for s in SIGNATURES}


def header_form(text: str) -> str:
    """Comparison form of a header: ``<`` as "under", B-03's normalisation, no spaces
    ("AccountCode" = "Account Code")."""
    return normalise(text.replace("<", " under ")).replace(" ", "")


def exact_map(signature: Signature, headers: Sequence[str]) -> dict[str, str]:
    """header → field key for the headers equal (normalised) to one of a field's names."""
    found: dict[str, str] = {}
    taken: set[str] = set()
    forms = {header: header_form(header) for header in headers}
    for item in signature.fields:
        names = [header_form(n) for n in item.names]
        for name in names:  # names are in preference order
            header = next((h for h, form in forms.items() if form == name and h not in found), None)
            if header is not None and item.key not in taken:
                found[header] = item.key
                taken.add(item.key)
                break
    return found


@dataclass(frozen=True)
class Candidate:
    export_type: str
    score: float
    missing: tuple[str, ...]


@dataclass(frozen=True)
class Detection:
    export_type: str
    score: float
    columns: dict[str, str]  # header → field key (exact matches)
    missing: tuple[str, ...]  # required field keys without a column
    suggestions: tuple[Candidate, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, object]:
        return {
            "export_type": self.export_type,
            "score": round(self.score, 3),
            "columns": self.columns,
            "missing": list(self.missing),
            "suggestions": [
                {
                    "export_type": c.export_type,
                    "score": round(c.score, 3),
                    "missing": list(c.missing),
                }
                for c in self.suggestions
            ],
        }


def _score(signature: Signature, headers: Sequence[str]) -> tuple[float, float, dict[str, str]]:
    """(score, share of all fields found, exact map)."""
    columns = exact_map(signature, headers)
    present = set(columns.values())
    forms = {header_form(h) for h in headers}
    share = len(present) / len(signature.fields)
    if any(header_form(name) in forms for name in signature.excluding):
        return 0.0, share, columns
    if any(key not in present for key in signature.required):
        return 0.0, share, columns
    counted = (*signature.required, *signature.supporting)
    return sum(1 for key in counted if key in present) / len(counted), share, columns


def _title_hint(titles: Iterable[str]) -> str | None:
    text = " ".join(titles).casefold()
    if "aged receivable" in text:
        return T.AGED_RECEIVABLES
    if "aged payable" in text:
        return T.AGED_PAYABLES
    return None


_SALES_VALUES = re.compile(r"sales|invoice\b|accrec", re.IGNORECASE)
_BILL_VALUES = re.compile(r"\bbill\b|supplier|accpay", re.IGNORECASE)


def _values_hint(sample: Sequence[Mapping[str, str]], columns: Mapping[str, str]) -> str | None:
    """Sales vs bills by the Type column, receivables vs payables by the Transaction column."""
    by_key = {key: header for header, key in columns.items()}
    for key, sales, purchases in (
        ("document_type", T.SALES_INVOICES, T.BILLS),
        ("transaction", T.AGED_RECEIVABLES, T.AGED_PAYABLES),
    ):
        header = by_key.get(key)
        if header is None:
            continue
        values = [row.get(header, "") for row in sample if row.get(header)]
        bills = sum(1 for v in values if _BILL_VALUES.search(v))
        sold = sum(1 for v in values if _SALES_VALUES.search(v) and not _BILL_VALUES.search(v))
        if bills > sold:
            return purchases
        if sold > bills:
            return sales
    return None


#: Pairs of exports with the same columns: settled by the title or the values.
TWINS: tuple[frozenset[str], ...] = (
    frozenset({T.SALES_INVOICES, T.BILLS}),
    frozenset({T.AGED_RECEIVABLES, T.AGED_PAYABLES}),
)


def detect_type(
    headers: Sequence[str],
    titles: Sequence[str] = (),
    sample: Sequence[Mapping[str, str]] = (),
) -> Detection:
    scored = []
    for signature in SIGNATURES:
        score, share, columns = _score(signature, headers)
        missing = tuple(k for k in signature.required if k not in set(columns.values()))
        scored.append((score, share, signature, columns, missing))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    best_score, _share, best, columns, missing = scored[0]
    if best_score >= MIN_SCORE:
        # Look-alike exports (both qualify): the title or the values decide, not the score.
        twins = next((pair for pair in TWINS if best.export_type in pair), frozenset())
        qualifying = {s[2].export_type: s for s in scored if s[0] > 0 and s[2].export_type in twins}
        if len(qualifying) == 2:
            hint = _title_hint(titles) or _values_hint(sample, columns)
            if hint in qualifying:
                best_score, _share, best, columns, missing = qualifying[hint]
        return Detection(best.export_type, best_score, columns, missing)
    candidates = sorted(scored, key=lambda item: item[1], reverse=True)
    suggestions = tuple(Candidate(s[2].export_type, s[1], s[4]) for s in candidates[:3] if s[1] > 0)
    return Detection(T.UNKNOWN, best_score, {}, (), suggestions)


def sheet_score(headers: Sequence[str]) -> float:
    """For the dialect detector's XLSX sheet pick (T-01-T09): the best signature score."""
    return max(_score(signature, headers)[0] for signature in SIGNATURES)
