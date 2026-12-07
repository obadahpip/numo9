"""A coherent synthetic Xero dataset for the T-01 loader, tie-out and property tests.

``Dataset`` keeps a Xero-side ledger (Xero codes, 820 Sales Tax as one account, debit positive)
while documents, payments, bank lines and journals are added, and writes the exports Xero would
give for it — chart of accounts, contacts, sales invoices and credit notes, bills and supplier
credits, manual journals, account transactions (every account's section, the way the report
lists each transaction under each account it touches), trial balances (at the day before the
conversion date and at every month-end after it) and the aged receivables / payables at the
conversion date. Everything is invented; amounts are exact to the cent so every trial balance
balances, as Xero's does.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

CENT = Decimal("0.01")
ZERO = Decimal("0")
HST = Decimal("13")
SALES_RATE = "ON HST 13% on Sales (13%)"
PURCHASE_RATE = "ON HST 13% on Purchases (13%)"

#: (code, name, Xero type, tax code)
CHART: tuple[tuple[str, str, str, str], ...] = (
    ("1010", "Chequing account", "Bank", "Tax Exempt (0%)"),
    ("1020", "Savings account", "Bank", "Tax Exempt (0%)"),
    ("610", "Accounts Receivable", "Current Asset", "Tax Exempt (0%)"),
    ("800", "Accounts Payable", "Current Liability", "Tax Exempt (0%)"),
    ("820", "Sales Tax", "Current Liability", "Tax Exempt (0%)"),
    ("3000", "Common Shares", "Equity", "Tax Exempt (0%)"),
    ("960", "Retained Earnings", "Equity", "Tax Exempt (0%)"),
    ("4000", "Sales", "Revenue", SALES_RATE),
    ("4100", "Consulting Revenue", "Revenue", SALES_RATE),
    ("5000", "Cost of Goods Sold", "Direct Costs", PURCHASE_RATE),
    ("6100", "Rent", "Expense", PURCHASE_RATE),
    ("6200", "Office Supplies", "Expense", PURCHASE_RATE),
    ("6300", "Bank Fees", "Expense", "Tax Exempt (0%)"),
)
NAMES = {code: name for code, name, _t, _x in CHART}
TYPES = {code: kind for code, _n, kind, _x in CHART}
BANKS = ("1010", "1020")


def money(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def tax_of(net: Decimal) -> Decimal:
    return (net * HST / 100).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class Line:
    description: str
    quantity: Decimal
    unit: Decimal
    account: str

    @property
    def net(self) -> Decimal:
        return money(self.quantity * self.unit)

    @property
    def tax(self) -> Decimal:
        return tax_of(self.net)


@dataclass
class Document:
    kind: str  # invoice | credit_note | bill | supplier_credit
    number: str
    contact: str
    date: dt.date
    lines: list[Line]
    paid: Decimal = ZERO

    @property
    def total(self) -> Decimal:
        return sum((ln.net + ln.tax for ln in self.lines), ZERO)

    @property
    def sales(self) -> bool:
        return self.kind in ("invoice", "credit_note")

    @property
    def sign(self) -> int:
        return -1 if self.kind in ("credit_note", "supplier_credit") else 1


@dataclass
class Movement:
    """One transaction as the account transactions report lists it."""

    date: dt.date
    source: str
    description: str
    reference: str
    contact: str
    lines: list[tuple[str, Decimal]]  # (code, debit positive)


@dataclass
class Dataset:
    conversion: dt.date = dt.date(2026, 7, 1)
    organisation: str = "Lakeview Test Supply Ltd"
    contacts: dict[str, tuple[str, str]] = field(default_factory=dict)  # id → (name, role)
    opening: dict[str, Decimal] = field(default_factory=dict)  # code → debit positive at C-1
    open_ar: list[tuple[str, str, dt.date, Decimal, Decimal]] = field(default_factory=list)
    open_ap: list[tuple[str, str, dt.date, Decimal, Decimal]] = field(default_factory=list)
    documents: list[Document] = field(default_factory=list)
    movements: list[Movement] = field(default_factory=list)
    journals: list[tuple[int, dt.date, str, list[tuple[str, Decimal, str]]]] = field(
        default_factory=list
    )
    last: dt.date | None = None

    # ---- building ---------------------------------------------------------------------------

    def contact(self, name: str, role: str = "customer") -> str:
        cid = f"00000000-0000-4000-8000-{len(self.contacts) + 1:012d}"
        self.contacts[cid] = (name, role)
        return cid

    def open_invoice(self, cid: str, number: str, date: dt.date, total: Any, owed: Any) -> None:
        self.open_ar.append((cid, number, date, money(total), money(owed)))
        self.opening["610"] = self.opening.get("610", ZERO) + money(owed)

    def open_bill(self, cid: str, number: str, date: dt.date, total: Any, owed: Any) -> None:
        self.open_ap.append((cid, number, date, money(total), money(owed)))
        self.opening["800"] = self.opening.get("800", ZERO) - money(owed)

    def balance(self, code: str, debit: Any) -> None:
        self.opening[code] = self.opening.get(code, ZERO) + money(debit)

    def close_opening(self) -> None:
        """Retained earnings takes what balances the opening trial balance (Xero's always does)."""
        self.opening["960"] = self.opening.get("960", ZERO) - sum(
            (v for k, v in self.opening.items() if k != "960"), ZERO
        )

    def document(
        self, kind: str, cid: str, number: str, date: dt.date, lines: list[Line]
    ) -> Document:
        made = Document(kind, number, cid, date, lines)
        self.documents.append(made)
        self._seen(date)
        return made

    def pay(self, doc: Document, date: dt.date, amount: Any, bank: str = "1010") -> None:
        amount = money(amount)
        doc.paid += amount
        sales = doc.sales
        control = "610" if sales else "800"
        sign = doc.sign
        received = amount * sign if sales else -amount * sign  # bank debit positive
        self.movements.append(
            Movement(
                date,
                "Receivable Payment" if sales else "Payable Payment",
                f"Payment: {self.contacts[doc.contact][0]}",
                doc.number,
                doc.contact,
                [(bank, received), (control, -received)],
            )
        )
        self._seen(date)

    def spend(
        self, date: dt.date, cid: str, code: str, net: Any, reference: str, bank: str = "1010"
    ) -> None:
        net = money(net)
        tax = tax_of(net) if code not in ("6300",) else ZERO
        self.movements.append(
            Movement(
                date,
                "Spend Money",
                reference,
                reference,
                cid,
                [(code, net), *([("820", tax)] if tax else []), (bank, -(net + tax))],
            )
        )
        self._seen(date)

    def receive(
        self, date: dt.date, cid: str, code: str, net: Any, reference: str, bank: str = "1010"
    ) -> None:
        net = money(net)
        tax = tax_of(net)
        self.movements.append(
            Movement(
                date,
                "Receive Money",
                reference,
                reference,
                cid,
                [(bank, net + tax), (code, -net), ("820", -tax)],
            )
        )
        self._seen(date)

    def transfer(
        self, date: dt.date, amount: Any, source: str = "1010", target: str = "1020"
    ) -> None:
        amount = money(amount)
        self.movements.append(
            Movement(
                date,
                "Bank Transfer",
                "Transfer",
                f"TRF-{len(self.movements) + 1}",
                "",
                [(target, amount), (source, -amount)],
            )
        )
        self._seen(date)

    def journal(self, date: dt.date, narration: str, lines: list[tuple[str, Any, str]]) -> None:
        number = len(self.journals) + 1
        self.journals.append((number, date, narration, [(c, money(a), d) for c, a, d in lines]))
        self._seen(date)

    def _seen(self, date: dt.date) -> None:
        self.last = max(self.last or date, date)

    # ---- the ledger -------------------------------------------------------------------------

    def postings(self) -> list[tuple[dt.date, str, Decimal, Movement | None]]:
        found: list[tuple[dt.date, str, Decimal, Movement | None]] = []
        for doc in self.documents:
            control = "610" if doc.sales else "800"
            s = doc.sign if doc.sales else -doc.sign  # debit sign of the control account
            found.append((doc.date, control, s * doc.total, None))
            for line in doc.lines:
                found.append((doc.date, line.account, -s * line.net, None))
                if line.tax:
                    found.append((doc.date, "820", -s * line.tax, None))
        for move in self.movements:
            for code, amount in move.lines:
                found.append((move.date, code, amount, move))
        for _n, date, _narr, lines in self.journals:
            for code, amount, _d in lines:
                found.append((date, code, amount, None))
        return found

    def balances(self, day: dt.date) -> dict[str, Decimal]:
        found = defaultdict(lambda: ZERO, self.opening)
        for date, code, amount, _m in self.postings():
            if date <= day:
                found[code] += amount
        return dict(found)

    def month_ends(self) -> list[dt.date]:
        ends = []
        day = self.conversion - dt.timedelta(days=1)
        ends.append(day)
        last = self.last or self.conversion
        while day < last:
            nxt = (day + dt.timedelta(days=1)).replace(day=28) + dt.timedelta(days=4)
            day = nxt - dt.timedelta(days=nxt.day)
            ends.append(day)
        return ends

    # ---- the exports ------------------------------------------------------------------------

    @staticmethod
    def _csv(rows: list[list[Any]], titles: tuple[str, ...] = ()) -> bytes:
        out = io.StringIO()
        writer = csv.writer(out, lineterminator="\n")
        for title in titles:
            writer.writerow([title])
        if titles:
            writer.writerow([])
        for row in rows:
            writer.writerow(["" if v is None else str(v) for v in row])
        return out.getvalue().encode()

    @staticmethod
    def _day(day: dt.date) -> str:
        return day.strftime("%d/%m/%Y")

    @staticmethod
    def _long(day: dt.date) -> str:
        return f"{day.day} {day.strftime('%B %Y')}"

    def chart(self) -> bytes:
        header = [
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
        rows = [header] + [[c, n, t, x, "", "No", "No", "No", "", "ACTIVE"] for c, n, t, x in CHART]
        return self._csv(rows)

    def contacts_file(self) -> bytes:
        header = [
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
        rows = [header]
        for n, (cid, (name, _role)) in enumerate(self.contacts.items(), start=1):
            rows.append(
                [
                    name,
                    cid,
                    f"C-{n:03d}",
                    f"c{n}@example.test",
                    "",
                    "",
                    "",
                    f"{n} Main Street",
                    "",
                    "Toronto",
                    "ON",
                    "M5V 2T6",
                    "Canada",
                    "",
                    "",
                    "CAD",
                    "ACTIVE",
                    "",
                    "",
                    "",
                ]
            )
        return self._csv(rows)

    def _documents(self, sales: bool) -> bytes:
        header = [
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
            "Type",
            "Status",
            "LineAmountTypes",
            "InvoiceID",
            "ContactID",
        ]
        rows: list[list[Any]] = [header]
        for n, doc in enumerate(d for d in self.documents if d.sales == sales):
            kind = {
                "invoice": "Sales invoice",
                "credit_note": "Sales credit note",
                "bill": "Bill",
                "supplier_credit": "Supplier credit note",
            }[doc.kind]
            status = "PAID" if doc.paid == doc.total else "AUTHORISED"
            rate = SALES_RATE if sales else PURCHASE_RATE
            for line in doc.lines:
                rows.append(
                    [
                        self.contacts[doc.contact][0],
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        doc.number,
                        "",
                        self._day(doc.date),
                        self._day(doc.date + dt.timedelta(days=30)),
                        doc.total,
                        "",
                        line.description,
                        line.quantity,
                        line.unit,
                        "",
                        line.account,
                        rate,
                        line.tax,
                        "",
                        "",
                        "CAD",
                        kind,
                        status,
                        "Exclusive",
                        f"{'a' if sales else 'b'}0000000-0000-4000-8000-{n:012d}",
                        doc.contact,
                    ]
                )
        return self._csv(rows)

    def journals_file(self) -> bytes:
        header = [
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
        rows: list[list[Any]] = [header]
        for number, date, narration, lines in self.journals:
            for code, amount, description in lines:
                rows.append(
                    [
                        narration,
                        date.strftime("%d-%m-%Y"),
                        description,
                        code,
                        "Tax Exempt (0%)",
                        amount,
                        "",
                        "",
                        number,
                        "POSTED",
                        "Test Bookkeeper",
                        date.strftime("%d-%m-%Y"),
                    ]
                )
        return self._csv(rows)

    def account_transactions(self) -> bytes:
        header = [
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
        sections: dict[str, list[list[Any]]] = defaultdict(list)
        for move in self.movements:
            contact = self.contacts.get(move.contact, ("", ""))[0]
            for code, amount in move.lines:
                sections[code].append(
                    [
                        move.date.strftime("%d %b %Y"),
                        move.source,
                        move.description,
                        move.reference,
                        amount if amount > 0 else "",
                        -amount if amount < 0 else "",
                        "",
                        amount,
                        "",
                        amount,
                        code,
                        NAMES[code],
                        contact,
                    ]
                )
        for number, date, narration, lines in self.journals:
            for code, amount, _d in lines:
                sections[code].append(
                    [
                        date.strftime("%d %b %Y"),
                        "Manual Journal",
                        narration,
                        f"#{number}",
                        amount if amount > 0 else "",
                        -amount if amount < 0 else "",
                        "",
                        amount,
                        "",
                        amount,
                        code,
                        NAMES[code],
                        "",
                    ]
                )
        rows = [header]
        for code in sorted(sections):
            rows.append([f"{code} - {NAMES[code]}"] + [""] * 12)
            rows.append(["", "", "Opening Balance"] + [""] * 10)
            rows.extend(sections[code])
            rows.append(["", "", f"Total {NAMES[code]}"] + [""] * 10)
        last = self.last or self.conversion
        return self._csv(
            rows,
            (
                "Account Transactions",
                self.organisation,
                f"For the period {self._long(self.conversion)} to {self._long(last)}",
            ),
        )

    def trial_balance(self, day: dt.date) -> bytes:
        rows: list[list[Any]] = [
            ["Account Code", "Account", "Account Type", "Debit - YTD", "Credit - YTD"]
        ]
        debit = credit = ZERO
        for code, amount in sorted(self.balances(day).items()):
            if amount == ZERO:
                continue
            rows.append(
                [
                    code,
                    NAMES[code],
                    TYPES[code],
                    amount if amount > 0 else "",
                    -amount if amount < 0 else "",
                ]
            )
            debit += max(amount, ZERO)
            credit += max(-amount, ZERO)
        rows.append(["", "Total", "", debit, credit])
        return self._csv(rows, ("Trial Balance", self.organisation, f"As at {self._long(day)}"))

    def _aged(
        self, items: list[tuple[str, str, dt.date, Decimal, Decimal]], title: str, word: str
    ) -> bytes:
        rows: list[list[Any]] = [
            [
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
        ]
        total = ZERO
        for cid, number, date, _t, owed in items:
            rows.append(
                [
                    self.contacts[cid][0],
                    self._day(date),
                    f"{word} {number}",
                    "",
                    self._day(date + dt.timedelta(days=30)),
                    owed,
                    0,
                    0,
                    0,
                    0,
                    0,
                    owed,
                ]
            )
            total += owed
        rows.append(["Total", "", "", "", "", "", "", "", "", "", "", total])
        day = self.conversion - dt.timedelta(days=1)
        return self._csv(rows, (title, self.organisation, f"As at {self._long(day)}"))

    def files(self, *, month_end_tbs: bool = True) -> list[tuple[str, str, bytes]]:
        made = [
            ("chart_of_accounts", "chart.csv", self.chart()),
            ("contacts", "contacts.csv", self.contacts_file()),
        ]
        if self.open_ar:
            made.append(
                (
                    "aged_receivables",
                    "aged_receivables.csv",
                    self._aged(self.open_ar, "Aged Receivables Detail", "Invoice"),
                )
            )
        if self.open_ap:
            made.append(
                (
                    "aged_payables",
                    "aged_payables.csv",
                    self._aged(self.open_ap, "Aged Payables Detail", "Bill"),
                )
            )
        if any(d.sales for d in self.documents):
            made.append(("sales_invoices", "sales.csv", self._documents(True)))
        if any(not d.sales for d in self.documents):
            made.append(("bills", "bills.csv", self._documents(False)))
        if self.journals:
            made.append(("manual_journals", "journals.csv", self.journals_file()))
        if self.movements or self.journals:
            made.append(
                ("account_transactions", "account_transactions.csv", self.account_transactions())
            )
        ends = self.month_ends() if month_end_tbs else self.month_ends()[:1]
        for day in ends:
            made.append(("trial_balance", f"tb_{day.isoformat()}.csv", self.trial_balance(day)))
        return made


def sample() -> Dataset:
    """A small, complete dataset: opening balances with open AR / AP, invoices, a credit note,
    bills, partial / full / over payments, spend and receive money, a transfer and a journal."""
    data = Dataset()
    lake = data.contact("Lakeshore Paddle Club")
    ridge = data.contact("Granite Ridge Lodge")
    supply = data.contact("Trailhead Supply Wholesale", "supplier")
    landlord = data.contact("Harbourfront Properties", "supplier")
    data.balance("1010", "25000.00")
    data.balance("3000", "-100.00")
    data.open_invoice(lake, "INV-0090", dt.date(2026, 6, 10), "1130.00", "1130.00")
    data.open_invoice(ridge, "INV-0095", dt.date(2026, 6, 20), "2260.00", "1260.00")
    data.open_bill(supply, "TS-1001", dt.date(2026, 6, 15), "565.00", "565.00")
    data.balance("4000", "-12000.00")  # year to date before the conversion (mid-year)
    data.balance("6100", "6000.00")
    data.close_opening()
    inv1 = data.document(
        "invoice",
        lake,
        "INV-0101",
        dt.date(2026, 7, 5),
        [
            Line("Tent", Decimal("4"), Decimal("289.00"), "4000"),
            Line("Fitting", Decimal("2"), Decimal("45.00"), "4100"),
        ],
    )
    inv2 = data.document(
        "invoice",
        ridge,
        "INV-0102",
        dt.date(2026, 7, 18),
        [Line("Backpacks", Decimal("10"), Decimal("139.50"), "4000")],
    )
    cn = data.document(
        "credit_note",
        ridge,
        "CN-0001",
        dt.date(2026, 7, 25),
        [Line("Returned backpack", Decimal("1"), Decimal("139.50"), "4000")],
    )
    bill = data.document(
        "bill",
        supply,
        "TS-2001",
        dt.date(2026, 7, 8),
        [Line("Stock", Decimal("12"), Decimal("160.00"), "5000")],
    )
    data.document(
        "bill",
        landlord,
        "RENT-07",
        dt.date(2026, 7, 1),
        [Line("July rent", Decimal("1"), Decimal("2000.00"), "6100")],
    )
    data.pay(inv1, dt.date(2026, 7, 20), inv1.total)
    data.pay(inv2, dt.date(2026, 8, 3), "500.00")
    data.pay(bill, dt.date(2026, 8, 7), bill.total)
    del cn
    data.spend(dt.date(2026, 7, 12), supply, "6200", "84.00", "Paper and toner")
    data.receive(dt.date(2026, 8, 12), lake, "4100", "300.00", "Workshop fee")
    data.transfer(dt.date(2026, 8, 15), "1000.00")
    data.journal(
        dt.date(2026, 8, 31),
        "Bank fees for August",
        [("6300", "12.50", "Monthly fee"), ("1010", "-12.50", "Monthly fee")],
    )
    return data


def scaled(invoice_lines: int, bank_lines: int, *, lines_per_invoice: int = 10) -> Dataset:
    """A large dataset for the T-01-T56 benchmark: ``invoice_lines`` sales invoice lines (invoices
    of ``lines_per_invoice`` lines, 40 customers) and ``bank_lines`` bank statement lines (spend
    and receive money, alternately, 20 suppliers), spread over July … September. Amounts are
    small and the opening bank balance large, so the bank never goes overdrawn."""
    data = Dataset()
    customers = [data.contact(f"Customer {n:02d}") for n in range(40)]
    suppliers = [data.contact(f"Supplier {n:02d}", "supplier") for n in range(20)]
    data.balance("1010", "5000000.00")
    data.balance("3000", "-100.00")
    data.close_opening()
    span = 92  # 1 July … 30 September
    invoices = max(1, -(-invoice_lines // lines_per_invoice))
    left = invoice_lines
    for n in range(invoices):
        count = min(lines_per_invoice, left)
        left -= count
        data.document(
            "invoice",
            customers[n % len(customers)],
            f"INV-{n + 1:06d}",
            data.conversion + dt.timedelta(days=n * span // invoices),
            [
                Line(
                    f"Item {k}",
                    Decimal(1 + k % 3),
                    money(10 + (n * 7 + k * 13) % 490),
                    "4000" if k % 2 else "4100",
                )
                for k in range(count)
            ],
        )
    for n in range(bank_lines):
        day = data.conversion + dt.timedelta(days=n * span // max(bank_lines, 1))
        amount = money(5 + (n * 11) % 295)
        if n % 2:
            data.receive(day, customers[n % len(customers)], "4100", amount, f"RCV-{n:06d}")
        else:
            code = ("6200", "6100", "6300")[n % 3]
            data.spend(day, suppliers[n % len(suppliers)], code, amount, f"SPD-{n:06d}")
    return data
