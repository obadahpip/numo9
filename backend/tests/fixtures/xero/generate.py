"""Build the synthetic Xero export fixtures (T-01-T02): ``python tests/fixtures/xero/generate.py``.

Every file is original sample data written for Numo9's tests — no real organisation's export is
copied. Two sample sets share one folder per export type:

- ``refined_*`` — the teardown organisation "REFINED" as docs/xero_teardown.md describes it
  (139 active accounts in the Canadian small-business layout plus 3 archived, 36 tax rates, the
  two manual journals of June 2026 crediting Petty Cash, the trial balance at 26 Oct 2026);
- ``sample_*`` — a small Ontario services and retail business ("Northbay Trail Outfitters",
  invented) with contacts, items, invoices, bills, fixed assets and aged balances.

Encoding / format variants (``*_utf8bom.csv``, ``*_cp1252.csv``, ``*.xlsx``, ``*_renamed.csv``)
exercise the detectors (T-01-T09 … T12). Running the script again rewrites the same bytes.
"""

from __future__ import annotations

import csv
import io
import zipfile
from collections.abc import Sequence
from pathlib import Path

HERE = Path(__file__).resolve().parent
CRLF = "\r\n"  # Xero's CSV exports use CRLF line ends


# ---- writers ----


def csv_text(rows: Sequence[Sequence[object]]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator=CRLF)
    for row in rows:
        writer.writerow(["" if cell is None else cell for cell in row])
    return buffer.getvalue()


def write_csv(path: Path, rows: Sequence[Sequence[object]], encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(csv_text(rows).encode(encoding))


def write_xlsx(path: Path, rows: Sequence[Sequence[object]], sheet: str = "Sheet1") -> None:
    """A minimal, deterministic XLSX (inline strings, numbers as numbers) without openpyxl's
    timestamps, so regenerating leaves the bytes unchanged."""

    def col(index: int) -> str:
        name = ""
        index += 1
        while index:
            index, rest = divmod(index - 1, 26)
            name = chr(65 + rest) + name
        return name

    def cell(ref: str, value: object) -> str:
        if value is None or value == "":
            return ""
        if isinstance(value, int | float) and not isinstance(value, bool):
            return f'<c r="{ref}"><v>{value}</v></c>'
        text = str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'

    body = "".join(
        f'<row r="{r + 1}">'
        + "".join(cell(f"{col(c)}{r + 1}", v) for c, v in enumerate(row))
        + "</row>"
        for r, row in enumerate(rows)
    )
    ns = "http://schemas.openxmlformats.org"
    parts = {
        "[Content_Types].xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Types xmlns="{ns}/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
            'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-'
            'officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.'
            'openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>'
        ),
        "_rels/.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{ns}/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{ns}/officeDocument/2006/relationships/'
            'officeDocument" Target="xl/workbook.xml"/></Relationships>'
        ),
        "xl/workbook.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<workbook xmlns="{ns}/spreadsheetml/2006/main" '
            f'xmlns:r="{ns}/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{sheet}" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<Relationships xmlns="{ns}/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{ns}/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet1.xml"/></Relationships>'
        ),
        "xl/worksheets/sheet1.xml": (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            f'<worksheet xmlns="{ns}/spreadsheetml/2006/main"><sheetData>{body}</sheetData>'
            "</worksheet>"
        ),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in parts.items():
            info = zipfile.ZipInfo(name, date_time=(2026, 10, 26, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, text)
    path.write_bytes(buffer.getvalue())


# ---- REFINED: chart of accounts (teardown §5.4) ----

EXEMPT = "Tax Exempt (0%)"

#: (code, name, Xero type) — 139 active accounts: Current Asset 12, Fixed Asset 21,
#: Non-current Asset 8, Current Liability 17, Non-current Liability 4, Equity 7, Revenue 17,
#: Expense 53 (teardown §5.4), system accounts included.
REFINED_ACCOUNTS: tuple[tuple[str, str, str], ...] = (
    # Current Asset (12)
    ("1000", "Petty Cash", "Current Asset"),
    ("1100", "Short-term Investments", "Current Asset"),
    ("1200", "Allowance for Doubtful Accounts", "Current Asset"),
    ("1210", "Employee Advances", "Current Asset"),
    ("1220", "Other Receivables", "Current Asset"),
    ("1300", "Prepaid Expenses", "Current Asset"),
    ("1310", "Prepaid Insurance", "Current Asset"),
    ("1400", "Income Taxes Recoverable", "Current Asset"),
    ("1420", "Due from Shareholder - Current", "Current Asset"),
    ("1450", "Accrued Revenue", "Current Asset"),
    ("1500", "Inventory", "Current Asset"),
    ("610", "Accounts Receivable", "Current Asset"),
    # Fixed Asset (21) — tangible with paired Accum. Amort., then the intangibles typed Fixed
    ("1700", "Land", "Fixed Asset"),
    ("1710", "Furniture & Fixtures", "Fixed Asset"),
    ("1711", "Accum. Amort. - Furniture & Fixtures", "Fixed Asset"),
    ("1720", "Computer Equipment", "Fixed Asset"),
    ("1721", "Accum. Amort. - Computer Equipment", "Fixed Asset"),
    ("1730", "Vehicles", "Fixed Asset"),
    ("1731", "Accum. Amort. - Vehicles", "Fixed Asset"),
    ("1740", "Equipment", "Fixed Asset"),
    ("1741", "Accum. Amort. - Equipment", "Fixed Asset"),
    ("1750", "Leasehold Improvements", "Fixed Asset"),
    ("1751", "Accum. Amort. - Leasehold Improvements", "Fixed Asset"),
    ("1760", "Building", "Fixed Asset"),
    ("1761", "Accum. Amort. - Building", "Fixed Asset"),
    ("1800", "Goodwill", "Fixed Asset"),
    ("1810", "Incorporation Costs", "Fixed Asset"),
    ("1811", "Accum. Amort. - Incorporation Costs", "Fixed Asset"),
    ("1820", "Research & Development", "Fixed Asset"),
    ("1821", "Accum. Amort. - Research & Development", "Fixed Asset"),
    ("1830", "Licenses", "Fixed Asset"),
    ("1840", "Software", "Fixed Asset"),
    ("1841", "Accum. Amort. - Software", "Fixed Asset"),
    # Non-current Asset (8)
    ("1900", "Long-term Investments", "Non-current Asset"),
    ("1910", "Due from Shareholder", "Non-current Asset"),
    ("1920", "Due from Related Company", "Non-current Asset"),
    ("1930", "Security Deposits", "Non-current Asset"),
    ("1940", "Deferred Income Tax Asset", "Non-current Asset"),
    ("1950", "Term Deposits", "Non-current Asset"),
    ("1960", "Loan to Employee", "Non-current Asset"),
    ("1970", "Other Long-term Assets", "Non-current Asset"),
    # Current Liability (17) — system accounts 800 … 877 included
    ("2200", "Accrued Liabilities", "Current Liability"),
    ("2210", "Customer Deposits", "Current Liability"),
    ("2220", "Deferred Revenue", "Current Liability"),
    ("2300", "Source Deductions Payable", "Current Liability"),
    ("2340", "WCB Payable", "Current Liability"),
    ("2350", "Vacation Payable", "Current Liability"),
    ("2400", "Corporate Income Taxes Payable", "Current Liability"),
    ("2500", "Credit Card Payable", "Current Liability"),
    ("2600", "Current Portion of Long-term Debt", "Current Liability"),
    ("2610", "Dividends Payable", "Current Liability"),
    ("800", "Accounts Payable", "Current Liability"),
    ("801", "Unpaid Expense Claims", "Current Liability"),
    ("803", "Wages Payable", "Current Liability"),
    ("820", "Sales Tax", "Current Liability"),
    ("840", "Historical Adjustment", "Current Liability"),
    ("860", "Rounding", "Current Liability"),
    ("877", "Tracking Transfers", "Current Liability"),
    # Non-current Liability (4)
    ("2700", "Bank Loan", "Non-current Liability"),
    ("2800", "Mortgage Payable", "Non-current Liability"),
    ("2850", "Deferred Income Tax Liability", "Non-current Liability"),
    ("2900", "Shareholder Loan", "Non-current Liability"),
    # Equity (7)
    ("3400", "Common Shares", "Equity"),
    ("3410", "Preferred Shares", "Equity"),
    ("3500", "Contributed Surplus", "Equity"),
    ("3550", "Dividends Paid", "Equity"),
    ("3560", "RDTOH", "Equity"),
    ("3580", "Capital Dividend Account", "Equity"),
    ("960", "Retained Earnings", "Equity"),
    # Revenue (17)
    ("4000", "Sales", "Revenue"),
    ("4010", "Sales - Services", "Revenue"),
    ("4020", "Sales - Products", "Revenue"),
    ("4030", "Consulting Revenue", "Revenue"),
    ("4040", "Subscription Revenue", "Revenue"),
    ("4050", "Commission Revenue", "Revenue"),
    ("4060", "Rental Revenue", "Revenue"),
    ("4100", "Sales Returns & Allowances", "Revenue"),
    ("4110", "Sales Discounts", "Revenue"),
    ("4200", "Shipping & Delivery Revenue", "Revenue"),
    ("4300", "Interest Income", "Revenue"),
    ("4310", "Dividend Income", "Revenue"),
    ("4400", "Gain on Sale of Assets", "Revenue"),
    ("4410", "Foreign Exchange Gain", "Revenue"),
    ("4450", "Government Grants", "Revenue"),
    ("4500", "Other Revenue", "Revenue"),
    ("4510", "Miscellaneous Income", "Revenue"),
    # Expense (53)
    ("5000", "Cost of Goods Sold", "Expense"),
    ("5010", "Purchases", "Expense"),
    ("5020", "Freight In", "Expense"),
    ("5030", "Subcontractors", "Expense"),
    ("5040", "Direct Labour", "Expense"),
    ("5100", "Wages & Salaries", "Expense"),
    ("5110", "EI Expense", "Expense"),
    ("5120", "CPP Expense", "Expense"),
    ("5130", "WCB Expense", "Expense"),
    ("5140", "Vacation Pay Expense", "Expense"),
    ("5150", "Employee Benefits", "Expense"),
    ("5200", "Accounting & Legal", "Expense"),
    ("5210", "Consulting Fees", "Expense"),
    ("5300", "Rent", "Expense"),
    ("5310", "Utilities", "Expense"),
    ("5320", "Telephone & Internet", "Expense"),
    ("5330", "Repairs & Maintenance", "Expense"),
    ("5340", "Cleaning", "Expense"),
    ("5400", "Insurance", "Expense"),
    ("5410", "Property Taxes", "Expense"),
    ("5500", "Office Supplies", "Expense"),
    ("5510", "Postage & Courier", "Expense"),
    ("5515", "Advertising & Promotions", "Expense"),
    ("5520", "Website & Hosting", "Expense"),
    ("5530", "Software Subscriptions", "Expense"),
    ("5540", "Dues & Memberships", "Expense"),
    ("5550", "Training & Education", "Expense"),
    ("5560", "Bank Charges", "Expense"),
    ("5570", "Interest Expense", "Expense"),
    ("5580", "Credit Card Fees", "Expense"),
    ("5590", "Business Fees & Licenses", "Expense"),
    ("5600", "Bad Debts", "Expense"),
    ("5610", "Donations", "Expense"),
    ("5700", "Vehicle - Fuel", "Expense"),
    ("5710", "Vehicle - Repairs", "Expense"),
    ("5720", "Vehicle - Insurance", "Expense"),
    ("5730", "Parking", "Expense"),
    ("5800", "Amortization Expense", "Expense"),
    ("5810", "Amortization of Intangibles", "Expense"),
    ("5820", "Loss on Sale of Assets", "Expense"),
    ("5830", "Foreign Exchange Loss", "Expense"),
    ("5900", "Meals & Entertainment", "Expense"),
    ("5905", "Meals & Entertainment (non-deductible)", "Expense"),
    ("5910", "Gifts", "Expense"),
    ("5920", "Travel", "Expense"),
    ("5930", "Conferences & Trade Shows", "Expense"),
    ("5940", "Small Tools & Equipment", "Expense"),
    ("5950", "Miscellaneous Expense", "Expense"),
    ("7050", "Current Income Taxes", "Expense"),
    ("7060", "Deferred Income Taxes", "Expense"),
    ("7080", "Penalties & Interest (non-deductible)", "Expense"),
    ("7100", "Income Tax Provision - Prior Years", "Expense"),
    ("7110", "Income Tax Recovery", "Expense"),
)

#: Archived accounts (shown in Xero's Archive tab) — 1230 still carries a balance.
REFINED_ARCHIVED: tuple[tuple[str, str, str, str], ...] = (
    ("1230", "Old Customer Receivable", "Current Asset", "120.00"),
    ("4520", "Discontinued Product Sales", "Revenue", "0.00"),
    ("5960", "Discontinued Office Lease", "Expense", "0.00"),
)

#: YTD balances at 26 Oct 2026 (teardown §9.4): debit positive.
REFINED_BALANCES: dict[str, str] = {
    "1000": "-994.17",
    "5515": "117.22",
    "5590": "300.00",
    "5920": "576.95",
}

COA_HEADER = [
    "*Code",
    "*Name",
    "*Type",
    "*Tax Code",
    "Description",
    "Dashboard",
    "Expense Claims",
    "Enable Payments",
    "Balance",
    "Status",
]


def refined_coa_rows() -> list[list[object]]:
    rows: list[list[object]] = [COA_HEADER]
    for code, name, kind in REFINED_ACCOUNTS:
        balance = REFINED_BALANCES.get(code, "0.00")
        rows.append([code, name, kind, EXEMPT, "", "No", "No", "No", balance, "ACTIVE"])
    for code, name, kind, balance in REFINED_ARCHIVED:
        rows.append([code, name, kind, EXEMPT, "", "No", "No", "No", balance, "ARCHIVED"])
    return rows


# ---- REFINED: tax rates (teardown §6.9) ----

TAX_HEADER = [
    "Tax Rate Name",
    "Total Rate",
    "Component 1",
    "Component 1 Rate",
    "Component 1 Non-recoverable",
    "Component 2",
    "Component 2 Rate",
    "Component 2 Non-recoverable",
    "Accounts Using",
    "On Tax Return",
]


def _rate_pairs() -> list[tuple[str, str, list[tuple[str, str, bool]]]]:
    """(name, total, components) for the 36 rates of the teardown organisation."""
    gst = ("GST", "5.00", False)
    pairs: list[tuple[str, str, list[tuple[str, str, bool]]]] = []

    def both(label: str, total: str, purchases: list[tuple[str, str, bool]]) -> None:
        sales = [(n, r, False) for n, r, _ in purchases]
        pairs.append((f"{label} on Purchases", total, purchases))
        pairs.append((f"{label} on Sales", total, sales))

    both("AB/NT/NU/YT GST 5%", "5.00", [gst])
    both("BC GST/PST 12%", "12.00", [gst, ("PST British Columbia", "7.00", True)])
    both("BC GST 5%", "5.00", [gst])
    both("MB GST/RST 12%", "12.00", [gst, ("RST Manitoba", "7.00", True)])
    both("MB GST/RST 13% (pre 1 July '19)", "13.00", [gst, ("RST Manitoba", "8.00", True)])
    both("MB GST 5%", "5.00", [gst])
    both("NB HST 15%", "15.00", [("HST", "15.00", False)])
    both("NL HST 15%", "15.00", [("HST", "15.00", False)])
    both("NS HST 14%", "14.00", [("HST", "14.00", False)])
    both("NS HST 15% (pre 1 April '25)", "15.00", [("HST", "15.00", False)])
    both("ON HST 13%", "13.00", [("HST", "13.00", False)])
    both("PE HST 15%", "15.00", [("HST", "15.00", False)])
    both("QC GST/QST 14.975%", "14.975", [gst, ("QST Quebec", "9.975", False)])
    both("SK GST/PST 11%", "11.00", [gst, ("PST Saskatchewan", "6.00", True)])
    both("SK GST 5%", "5.00", [gst])
    pairs.append(("QC GST 5% on Purchases", "5.00", [gst]))
    for name in (
        "Exempt Sales",
        "Sales Tax on Imports",
        "Tax Exempt",
        "Tax on Purchases",
        "Tax on Sales",
    ):
        pairs.append((name, "0.00", [("Other", "0.00", False)]))
    return pairs


def refined_tax_rows() -> list[list[object]]:
    rows: list[list[object]] = [TAX_HEADER]
    for name, total, components in _rate_pairs():
        cells: list[object] = [f"{name} ({total.rstrip('0').rstrip('.')}%)", total]
        for index in range(2):
            if index < len(components):
                label, rate, non_recoverable = components[index]
                cells += [label, rate, "Yes" if non_recoverable else "No"]
            else:
                cells += ["", "", ""]
        accounts = len(REFINED_ACCOUNTS) + len(REFINED_ARCHIVED) if name == "Tax Exempt" else 0
        cells += [accounts, "Yes" if total != "0.00" else "No"]
        rows.append(cells)
    return rows


# ---- REFINED: manual journals, account transactions, trial balance ----

JOURNAL_HEADER = [
    "*Narration",
    "*Date",
    "Description",
    "*AccountCode",
    "*TaxRate",
    "*Amount",
    "TrackingName1",
    "TrackingOption1",
    "JournalNumber",
    "Status",
    "PostedBy",
    "PostedOn",
]

REFINED_JOURNALS: tuple[tuple[str, str, int, str, list[tuple[str, str, str]]], ...] = (
    (
        "Ontario Corporation",
        "03-06-2026",
        1,
        "15-06-2026",
        [
            ("Annual corporate filing fee", "5590", "300.00"),
            ("Trade show booth banner", "5515", "26.99"),
            ("Printed brochures", "5515", "89.10"),
            ("Printed brochures - tax", "5515", "1.13"),
            ("Paid from petty cash", "1000", "-417.22"),
        ],
    ),
    (
        "Las Vegas Trade Show",
        "15-06-2026",
        2,
        "15-06-2026",
        [
            ("Airfare and hotel", "5920", "576.95"),
            ("Paid from petty cash", "1000", "-576.95"),
        ],
    ),
)


def refined_journal_rows() -> list[list[object]]:
    rows: list[list[object]] = [JOURNAL_HEADER]
    for narration, date, number, posted_on, lines in REFINED_JOURNALS:
        for description, account, amount in lines:
            rows.append(
                [
                    narration,
                    date,
                    description,
                    account,
                    EXEMPT,
                    amount,
                    "",
                    "",
                    number,
                    "POSTED",
                    "Sample Bookkeeper",
                    posted_on,
                ]
            )
    return rows


TRANSACTIONS_HEADER = [
    "Date",
    "Source",
    "Description",
    "Reference",
    "Debit",
    "Credit",
    "Running Balance",
    "Gross",
    "Tax",
    "Net",
    "Account Code",
    "Account",
    "Contact",
]


def refined_transactions_rows() -> list[list[object]]:
    """The Account Transactions report: title rows, then one section per account."""
    rows: list[list[object]] = [
        ["Account Transactions"],
        ["REFINED"],
        ["For the period 1 January 2026 to 26 October 2026"],
        [],
        TRANSACTIONS_HEADER,
        ["1000 - Petty Cash"],
        ["", "", "Opening Balance", "", "", "", "0.00"],
        [
            "03 Jun 2026",
            "Manual Journal",
            "Ontario Corporation",
            "#1",
            "",
            "417.22",
            "-417.22",
            "-417.22",
            "0.00",
            "-417.22",
            "1000",
            "Petty Cash",
            "",
        ],
        [
            "15 Jun 2026",
            "Manual Journal",
            "Las Vegas Trade Show",
            "#2",
            "",
            "576.95",
            "-994.17",
            "-576.95",
            "0.00",
            "-576.95",
            "1000",
            "Petty Cash",
            "",
        ],
        ["", "", "Total Petty Cash", "", "0.00", "994.17", "-994.17"],
        ["", "", "Closing Balance", "", "", "", "-994.17"],
    ]
    return rows


TB_HEADER = ["Account Code", "Account", "Account Type", "Debit - YTD", "Credit - YTD"]


def refined_tb_rows() -> list[list[object]]:
    names = {code: (name, kind) for code, name, kind in REFINED_ACCOUNTS}
    rows: list[list[object]] = [
        ["Trial Balance"],
        ["REFINED"],
        ["As at 26 October 2026"],
        [],
        TB_HEADER,
    ]
    for code in ("1000", "5515", "5590", "5920"):
        name, kind = names[code]
        amount = REFINED_BALANCES[code]
        debit, credit = ("", amount.lstrip("-")) if amount.startswith("-") else (amount, "")
        rows.append(
            [code, name, kind, float(debit) if debit else "", float(credit) if credit else ""]
        )
    rows.append(["", "Total", "", 994.17, 994.17])
    return rows


# ---- sample set: Northbay Trail Outfitters (Ontario) ----

CONTACT_HEADER = [
    "*ContactName",
    "ContactID",
    "AccountNumber",
    "EmailAddress",
    "FirstName",
    "LastName",
    "POAttentionTo",
    "POAddressLine1",
    "POAddressLine2",
    "POCity",
    "PORegion",
    "POPostalCode",
    "POCountry",
    "PhoneNumber",
    "TaxNumber",
    "DefaultCurrency",
    "ContactStatus",
    "Person1FirstName",
    "Person1LastName",
    "Person1Email",
]

SAMPLE_CONTACTS: tuple[tuple[object, ...], ...] = (
    (
        "Lakeshore Paddle Club",
        "c1a7e0f2-0001-4b9a-9d1e-1a2b3c4d5e01",
        "CUS-001",
        "accounts@lakeshorepaddle.example",
        "Mira",
        "Okafor",
        "",
        "41 Harbour Road",
        "",
        "Kingston",
        "ON",
        "K7L 2Z4",
        "Canada",
        "613-555-0141",
        "",
        "CAD",
        "ACTIVE",
        "Dev",
        "Raman",
        "dev@lakeshorepaddle.example",
    ),
    (
        "Granite Ridge Lodge",
        "c1a7e0f2-0002-4b9a-9d1e-1a2b3c4d5e02",
        "CUS-002",
        "billing@graniteridge.example",
        "Paul",
        "Tremblay",
        "",
        "9 Côte des Pins",
        "",
        "Gatineau",
        "QC",
        "J8T 4R2",
        "Canada",
        "819-555-0102",
        "",
        "CAD",
        "ACTIVE",
        "",
        "",
        "",
    ),
    (
        "Cedar Coast Rentals",
        "c1a7e0f2-0003-4b9a-9d1e-1a2b3c4d5e03",
        "CUS-003",
        "ops@cedarcoast.example",
        "Hana",
        "Sato",
        "",
        "220 Marine Drive",
        "Unit 4",
        "Victoria",
        "BC",
        "V8V 1A1",
        "Canada",
        "250-555-0193",
        "",
        "CAD",
        "ACTIVE",
        "",
        "",
        "",
    ),
    (
        "Cedar Coast Rentals",
        "c1a7e0f2-0004-4b9a-9d1e-1a2b3c4d5e04",
        "",
        "ops@cedarcoast.example",
        "",
        "",
        "",
        "220 Marine Drive",
        "Unit 4",
        "Victoria",
        "BC",
        "V8V 1A1",
        "Canada",
        "",
        "",
        "CAD",
        "ACTIVE",
        "",
        "",
        "",
    ),
    (
        "Trailhead Supply Wholesale",
        "c1a7e0f2-0005-4b9a-9d1e-1a2b3c4d5e05",
        "SUP-001",
        "orders@trailheadsupply.example",
        "Grace",
        "Lindqvist",
        "",
        "1800 Industrial Pkwy",
        "",
        "Mississauga",
        "ON",
        "L5T 1C4",
        "Canada",
        "905-555-0177",
        "812345673RT0001",
        "CAD",
        "ACTIVE",
        "",
        "",
        "",
    ),
    (
        "Prairie Canvas Works",
        "c1a7e0f2-0006-4b9a-9d1e-1a2b3c4d5e06",
        "SUP-002",
        "sales@prairiecanvas.example",
        "Owen",
        "Bauer",
        "",
        "55 Railway Ave",
        "",
        "Saskatoon",
        "SK",
        "S7K 0A1",
        "Canada",
        "306-555-0120",
        "",
        "CAD",
        "ACTIVE",
        "",
        "",
        "",
    ),
    (
        "Summit Outdoor Imports LLC",
        "c1a7e0f2-0007-4b9a-9d1e-1a2b3c4d5e07",
        "SUP-003",
        "ap@summitimports.example",
        "",
        "",
        "Accounts Payable",
        "77 Commerce St",
        "",
        "Buffalo",
        "NY",
        "14203",
        "United States",
        "",
        "",
        "USD",
        "ACTIVE",
        "",
        "",
        "",
    ),
    (
        "Old Harbour Marina",
        "c1a7e0f2-0008-4b9a-9d1e-1a2b3c4d5e08",
        "CUS-004",
        "",
        "",
        "",
        "",
        "3 Wharf Lane",
        "",
        "Halifax",
        "NS",
        "B3H 1A1",
        "Canada",
        "",
        "",
        "CAD",
        "ARCHIVED",
        "",
        "",
        "",
    ),
)

INVOICE_HEADER = [
    "*ContactName",
    "EmailAddress",
    "POAddressLine1",
    "POCity",
    "PORegion",
    "POPostalCode",
    "POCountry",
    "*InvoiceNumber",
    "Reference",
    "*InvoiceDate",
    "*DueDate",
    "Total",
    "InventoryItemCode",
    "*Description",
    "*Quantity",
    "*UnitAmount",
    "Discount",
    "*AccountCode",
    "*TaxType",
    "TaxAmount",
    "TrackingName1",
    "TrackingOption1",
    "Currency",
    "BrandingTheme",
    "Type",
    "Status",
    "LineAmountTypes",
    "InvoiceID",
    "ContactID",
]

#: (number, contact#, date, due, type, status, amounts, lines[(item, desc, qty, unit, acct, tax,
#: tax amount)])
SAMPLE_INVOICES: tuple[tuple[object, ...], ...] = (
    (
        "INV-0101",
        0,
        "05/07/2026",
        "04/08/2026",
        "Sales invoice",
        "PAID",
        "Exclusive",
        [
            (
                "TENT-2P",
                "Two-person trail tent",
                "4",
                "289.00",
                "4020",
                "ON HST 13% on Sales (13%)",
                "150.28",
            ),
            ("", "Fitting service", "2", "45.00", "4010", "ON HST 13% on Sales (13%)", "11.70"),
        ],
    ),
    (
        "INV-0102",
        1,
        "18/07/2026",
        "17/08/2026",
        "Sales invoice",
        "AUTHORISED",
        "Exclusive",
        [
            (
                "PACK-45L",
                "45 L backpack",
                "10",
                "139.50",
                "4020",
                "QC GST/QST 14.975% on Sales (14.975%)",
                "208.90",
            )
        ],
    ),
    (
        "INV-0103",
        2,
        "02/08/2026",
        "01/09/2026",
        "Sales invoice",
        "AUTHORISED",
        "Inclusive",
        [
            (
                "",
                "Guided paddle day (tax included)",
                "3",
                "168.00",
                "4010",
                "BC GST/PST 12% on Sales (12%)",
                "54.00",
            )
        ],
    ),
    (
        "INV-0104",
        0,
        "13/08/2026",
        "12/09/2026",
        "Sales invoice",
        "VOIDED",
        "Exclusive",
        [("", "Cancelled order", "1", "100.00", "4020", "ON HST 13% on Sales (13%)", "13.00")],
    ),
    (
        "CN-0007",
        0,
        "20/08/2026",
        "20/08/2026",
        "Sales credit note",
        "AUTHORISED",
        "Exclusive",
        [
            (
                "TENT-2P",
                "Return - two-person trail tent",
                "1",
                "289.00",
                "4020",
                "ON HST 13% on Sales (13%)",
                "37.57",
            )
        ],
    ),
    (
        "INV-0105",
        1,
        "31/08/2026",
        "30/09/2026",
        "Sales invoice",
        "AUTHORISED",
        "Exclusive",
        [
            (
                "",
                "Zero-value warranty replacement",
                "1",
                "0.00",
                "4020",
                "ON HST 13% on Sales (13%)",
                "0.00",
            )
        ],
    ),
)

SAMPLE_BILLS: tuple[tuple[object, ...], ...] = (
    (
        "TS-88412",
        4,
        "08/07/2026",
        "07/08/2026",
        "Bill",
        "PAID",
        "Exclusive",
        [
            (
                "TENT-2P",
                "Two-person trail tent (wholesale)",
                "12",
                "160.00",
                "1500",
                "ON HST 13% on Purchases (13%)",
                "249.60",
            )
        ],
    ),
    (
        "PCW-3301",
        5,
        "22/07/2026",
        "21/08/2026",
        "Bill",
        "AUTHORISED",
        "Exclusive",
        [
            (
                "",
                "Canvas repair kits",
                "20",
                "18.50",
                "5010",
                "SK GST/PST 11% on Purchases (11%)",
                "40.70",
            )
        ],
    ),
    (
        "SOI-2026-14",
        6,
        "11/08/2026",
        "10/09/2026",
        "Bill",
        "AUTHORISED",
        "Exclusive",
        [
            (
                "PACK-45L",
                "45 L backpack (import, USD)",
                "15",
                "62.00",
                "1500",
                "Sales Tax on Imports (0%)",
                "0.00",
            )
        ],
    ),
    (
        "TS-88412",
        4,
        "25/08/2026",
        "24/09/2026",
        "Bill",
        "AUTHORISED",
        "Exclusive",
        [
            (
                "",
                "Freight - duplicate supplier number",
                "1",
                "75.00",
                "5020",
                "ON HST 13% on Purchases (13%)",
                "9.75",
            )
        ],
    ),
    (
        "TS-CR-19",
        4,
        "29/08/2026",
        "29/08/2026",
        "Supplier credit note",
        "AUTHORISED",
        "Exclusive",
        [
            (
                "TENT-2P",
                "Damaged tent returned",
                "1",
                "160.00",
                "1500",
                "ON HST 13% on Purchases (13%)",
                "20.80",
            )
        ],
    ),
)

BILL_HEADER = [h for h in INVOICE_HEADER if h not in ("BrandingTheme",)]


def _documents(
    header: list[str], documents: tuple[tuple[object, ...], ...], prefix: str
) -> list[list[object]]:
    rows: list[list[object]] = [header]
    for index, (number, who, date, due, kind, status, amounts, lines) in enumerate(documents):
        contact = SAMPLE_CONTACTS[int(who)]  # type: ignore[call-overload]
        currency = str(contact[15])
        net = 0.0
        tax = 0.0
        for _item, _desc, qty, unit, _acct, _rate, tax_amount in lines:  # type: ignore[attr-defined]
            net += float(qty) * float(unit)
            tax += float(tax_amount)
        total = net if amounts == "Inclusive" else net + tax
        for item, desc, qty, unit, acct, rate, tax_amount in lines:  # type: ignore[attr-defined]
            values = {
                "*ContactName": contact[0],
                "EmailAddress": contact[3],
                "POAddressLine1": contact[7],
                "POCity": contact[9],
                "PORegion": contact[10],
                "POPostalCode": contact[11],
                "POCountry": contact[12],
                "*InvoiceNumber": number,
                "Reference": "",
                "*InvoiceDate": date,
                "*DueDate": due,
                "Total": f"{total:.2f}",
                "InventoryItemCode": item,
                "*Description": desc,
                "*Quantity": qty,
                "*UnitAmount": unit,
                "Discount": "",
                "*AccountCode": acct,
                "*TaxType": rate,
                "TaxAmount": tax_amount,
                "TrackingName1": "",
                "TrackingOption1": "",
                "Currency": currency,
                "BrandingTheme": "Standard",
                "Type": kind,
                "Status": status,
                "LineAmountTypes": amounts,
                "InvoiceID": f"{prefix}{index + 1:04d}-7d2c-4e1a-9b3f-000000000000",
                "ContactID": contact[1],
            }
            rows.append([values[h] for h in header])
    return rows


ITEM_HEADER = [
    "*ItemCode",
    "ItemName",
    "Quantity",
    "PurchasesDescription",
    "PurchasesUnitPrice",
    "PurchasesAccount",
    "PurchasesTaxRate",
    "SalesDescription",
    "SalesUnitPrice",
    "SalesAccount",
    "SalesTaxRate",
    "InventoryAssetAccount",
    "CostOfGoodsSoldAccount",
    "TotalValue",
    "Status",
]

SAMPLE_ITEMS: tuple[tuple[object, ...], ...] = (
    (
        "TENT-2P",
        "Two-person trail tent",
        "11",
        "Two-person trail tent",
        "160.00",
        "",
        "ON HST 13% on Purchases (13%)",
        "Two-person trail tent",
        "289.00",
        "4020",
        "ON HST 13% on Sales (13%)",
        "1500",
        "5000",
        "1760.00",
        "ACTIVE",
    ),
    (
        "PACK-45L",
        "45 L backpack",
        "5",
        "45 L backpack",
        "84.00",
        "",
        "Sales Tax on Imports (0%)",
        "45 L backpack",
        "139.50",
        "4020",
        "ON HST 13% on Sales (13%)",
        "1500",
        "5000",
        "420.00",
        "ACTIVE",
    ),
    (
        "FIT-SVC",
        "Fitting service",
        "",
        "",
        "",
        "",
        "",
        "Fitting service (per hour)",
        "45.00",
        "4010",
        "ON HST 13% on Sales (13%)",
        "",
        "",
        "",
        "ACTIVE",
    ),
    (
        "STOVE-1",
        "Compact camp stove",
        "",
        "Compact camp stove",
        "31.00",
        "5010",
        "ON HST 13% on Purchases (13%)",
        "Compact camp stove",
        "59.00",
        "4020",
        "ON HST 13% on Sales (13%)",
        "",
        "",
        "",
        "ARCHIVED",
    ),
)

ASSET_HEADER = [
    "*AssetName",
    "*AssetNumber",
    "PurchaseDate",
    "PurchasePrice",
    "AssetType",
    "Description",
    "SerialNumber",
    "Book_DepreciationStartDate",
    "Book_DepreciationMethod",
    "Book_AveragingMethod",
    "Book_Rate",
    "Book_EffectiveLife",
    "Book_ResidualValue",
    "Book_OpeningBookAccumulatedDepreciation",
    "AccountCode",
    "AccumulatedDepreciationAccountCode",
    "DepreciationExpenseAccountCode",
    "Status",
]

SAMPLE_ASSETS: tuple[tuple[object, ...], ...] = (
    (
        "Showroom display shelving",
        "FA-0001",
        "14/03/2024",
        "4200.00",
        "Furniture & Fixtures",
        "Oak shelving, 6 bays",
        "",
        "14/03/2024",
        "DiminishingValue100",
        "FullMonth",
        "20",
        "",
        "0.00",
        "1386.00",
        "1710",
        "1711",
        "5800",
        "Registered",
    ),
    (
        "Office desk set",
        "FA-0002",
        "02/09/2025",
        "1350.00",
        "Furniture & Fixtures",
        "Two desks and chairs",
        "",
        "02/09/2025",
        "DiminishingValue100",
        "FullMonth",
        "20",
        "",
        "0.00",
        "90.00",
        "1710",
        "1711",
        "5800",
        "Registered",
    ),
    (
        "Point-of-sale laptop",
        "FA-0003",
        "10/01/2026",
        "1899.00",
        "Computer Equipment",
        "14-inch laptop for the till",
        "SN-PX14-2291",
        "10/01/2026",
        "DiminishingValue100",
        "FullMonth",
        "55",
        "",
        "0.00",
        "0.00",
        "1720",
        "1721",
        "5800",
        "Registered",
    ),
    (
        "Delivery van",
        "FA-0004",
        "21/05/2025",
        "38500.00",
        "Vehicles",
        "Cargo van for rentals",
        "VIN-1FT-NB-0042",
        "21/05/2025",
        "DiminishingValue100",
        "FullMonth",
        "30",
        "",
        "0.00",
        "5775.00",
        "1730",
        "1731",
        "5800",
        "Registered",
    ),
    (
        "Executive car",
        "FA-0005",
        "03/02/2026",
        "62000.00",
        "Vehicles",
        "Passenger vehicle over the prescribed cost",
        "",
        "03/02/2026",
        "DiminishingValue100",
        "FullMonth",
        "30",
        "",
        "0.00",
        "0.00",
        "1730",
        "1731",
        "5800",
        "Registered",
    ),
    (
        "Inventory software licence",
        "FA-0006",
        "01/04/2025",
        "2400.00",
        "Software",
        "Perpetual licence",
        "",
        "01/04/2025",
        "StraightLine",
        "FullMonth",
        "",
        "3",
        "0.00",
        "1000.00",
        "1840",
        "1841",
        "5810",
        "Registered",
    ),
)

AGED_HEADER = [
    "Contact",
    "Date",
    "Transaction",
    "Reference",
    "Due Date",
    "Current",
    "< 1 Month",
    "1 Month",
    "2 Months",
    "3 Months",
    "Older",
    "Total",
]


def aged_rows(title: str, lines: list[list[object]]) -> list[list[object]]:
    total = round(sum(float(line[-1]) for line in lines), 2)
    return [
        [title],
        ["Northbay Trail Outfitters"],
        ["As at 30 June 2026"],
        [],
        AGED_HEADER,
        *lines,
        ["Total", "", "", "", "", "", "", "", "", "", "", total],
    ]


SAMPLE_AR: list[list[object]] = [
    [
        "Lakeshore Paddle Club",
        "12/05/2026",
        "Invoice INV-0088",
        "",
        "11/06/2026",
        0,
        0,
        452.0,
        0,
        0,
        0,
        452.0,
    ],
    [
        "Granite Ridge Lodge",
        "20/06/2026",
        "Invoice INV-0097",
        "PO 5521",
        "20/07/2026",
        1149.75,
        0,
        0,
        0,
        0,
        0,
        1149.75,
    ],
    [
        "Cedar Coast Rentals",
        "01/03/2026",
        "Invoice INV-0071",
        "",
        "31/03/2026",
        0,
        0,
        0,
        0,
        224.0,
        0,
        224.0,
    ],
]

SAMPLE_AP: list[list[object]] = [
    [
        "Trailhead Supply Wholesale",
        "15/06/2026",
        "Bill TS-88190",
        "",
        "15/07/2026",
        2034.0,
        0,
        0,
        0,
        0,
        0,
        2034.0,
    ],
    [
        "Prairie Canvas Works",
        "02/05/2026",
        "Bill PCW-3255",
        "",
        "01/06/2026",
        0,
        0,
        310.8,
        0,
        0,
        0,
        310.8,
    ],
]


def renamed(rows: list[list[object]], names: dict[str, str]) -> list[list[object]]:
    """Same data, headers renamed and columns reversed (a hand-edited export)."""
    header = [names.get(str(h), str(h)) for h in rows[0]]
    return [list(reversed(header))] + [list(reversed(row)) for row in rows[1:]]


def main() -> None:
    coa = refined_coa_rows()
    write_csv(HERE / "chart_of_accounts" / "refined_chart_of_accounts.csv", coa)
    write_csv(
        HERE / "chart_of_accounts" / "refined_chart_of_accounts_utf8bom.csv", coa, "utf-8-sig"
    )
    write_xlsx(HERE / "chart_of_accounts" / "refined_chart_of_accounts.xlsx", coa, "Accounts")
    write_csv(
        HERE / "chart_of_accounts" / "refined_chart_of_accounts_renamed.csv",
        renamed(
            coa,
            {
                "*Code": "Account No.",
                "*Name": "Account Title",
                "*Type": "Category",
                "*Tax Code": "Default Tax",
            },
        ),
    )
    write_csv(HERE / "tax_rates" / "refined_tax_rates.csv", refined_tax_rows())
    write_csv(HERE / "manual_journals" / "refined_manual_journals.csv", refined_journal_rows())
    write_csv(
        HERE / "account_transactions" / "refined_account_transactions.csv",
        refined_transactions_rows(),
    )
    write_xlsx(
        HERE / "trial_balance" / "refined_trial_balance.xlsx", refined_tb_rows(), "Trial Balance"
    )
    contacts = [CONTACT_HEADER, *[list(c) for c in SAMPLE_CONTACTS]]
    write_csv(HERE / "contacts" / "sample_contacts.csv", contacts)
    write_csv(HERE / "contacts" / "sample_contacts_cp1252.csv", contacts, "cp1252")
    write_csv(HERE / "items" / "sample_items.csv", [ITEM_HEADER, *[list(i) for i in SAMPLE_ITEMS]])
    write_csv(
        HERE / "sales_invoices" / "sample_sales_invoices.csv",
        _documents(INVOICE_HEADER, SAMPLE_INVOICES, "a1b2"),
    )
    write_csv(HERE / "bills" / "sample_bills.csv", _documents(BILL_HEADER, SAMPLE_BILLS, "b2c3"))
    write_csv(
        HERE / "fixed_assets" / "sample_fixed_assets.csv",
        [ASSET_HEADER, *[list(a) for a in SAMPLE_ASSETS]],
    )
    write_xlsx(
        HERE / "aged_receivables" / "sample_aged_receivables.xlsx",
        aged_rows("Aged Receivables Detail", SAMPLE_AR),
        "Aged Receivables",
    )
    write_xlsx(
        HERE / "aged_payables" / "sample_aged_payables.xlsx",
        aged_rows("Aged Payables Detail", SAMPLE_AP),
        "Aged Payables",
    )


if __name__ == "__main__":
    main()
