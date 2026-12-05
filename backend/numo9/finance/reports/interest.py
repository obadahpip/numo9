"""Interest expense and income by loan and period (FN-05-T04, wireframe FN-05.2): accrued vs paid,
in one book, tied to the GL interest accounts.

``interest_report(organisation, date_from, date_to, book="accounting", by="loan")`` →
``InterestReport`` with two sections:

- **interest expense** — the GL accounts: every borrowed loan's interest account and the
  credit-terms interest expense and penalty accounts (FN-04 mapping, else the chart's defaults);
- **interest income** — every lent loan's interest account and the credit-terms interest income
  account. An account in both lists counts as expense.

The posted lines of those accounts in the period and the book are attributed, in this order:

1. to a **loan** — its own journals (source ``finance.loan`` with the loan's id) on its interest
   account: payments, month-end accruals and their reversals, statement interest;
2. to **supplier interest (credit terms)** — the journals of the interest bills FN-04 recorded
   (``SupplierInterest``), expense side;
3. to **late interest charged to customers** — the journals of the D-07 / FN-04 interest invoices
   (``LateFeeCharge.fee_invoice``), income side;
4. to **tax adjustments (K-07)** — tax-only lines (``book = tax``: tax-adjustment journals), so
   only the tax book has them;
5. anything else to **other entries** (a manual journal to an interest account): shown, never
   hidden.

So each section's accrued total **is** the GL movement of its accounts in the book (expense:
debits − credits; income: credits − debits) — the tie-out of the business rule "interest = GL
interest accounts per book" holds by construction, and ``gl_expense`` / ``gl_income`` are read
separately to prove it.

**Accrued** is the P&L charge of the period (the attributed lines); **paid** is the cash: the
interest of the loan's payment and statement-interest postings whose journal is posted and dated in
the period (``continuity.interest_paid``) — loans only (credit-terms interest is settled with its
bill or invoice and has no paid figure here). ``by="month"`` adds, under each loan, one row per
calendar month of the period with its accrued and paid figures (totals unchanged).
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.db.models.functions import TruncMonth
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .continuity import SOURCE_TYPE, report_loans

ZERO = Decimal("0.00")
EXPENSE, INCOME = "expense", "income"
BY = ("loan", "month")
SUPPLIER, CUSTOMER = "supplier_interest", "customer_interest"
TAX, OTHER = "tax_adjustments", "other"


@dataclass
class InterestRow:
    key: str
    label: str
    section: str
    accrued: Decimal = ZERO
    paid: Decimal | None = None
    loan: Any = None
    #: by month: ``{first day of the month: [accrued, paid]}``.
    months: dict[dt.date, list[Decimal]] = field(default_factory=dict)

    @property
    def outstanding(self) -> Decimal | None:
        return None if self.paid is None else self.accrued - self.paid

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "section": self.section,
            "loan": None if self.loan is None else str(self.loan.public_id),
            "accrued": f"{self.accrued:.2f}",
            "paid": None if self.paid is None else f"{self.paid:.2f}",
            "outstanding": None if self.outstanding is None else f"{self.outstanding:.2f}",
            "months": [
                {"month": month.strftime("%Y-%m"), "accrued": f"{a:.2f}", "paid": f"{p:.2f}"}
                for month, (a, p) in sorted(self.months.items())
            ],
        }


@dataclass
class InterestReport:
    date_from: dt.date
    date_to: dt.date
    book: str
    by: str
    rows: list[InterestRow]
    gl_expense: Decimal = ZERO
    gl_income: Decimal = ZERO
    accounts: dict[str, list[Any]] = field(default_factory=dict)

    def section(self, name: str) -> list[InterestRow]:
        return [row for row in self.rows if row.section == name]

    def accrued(self, name: str) -> Decimal:
        return sum((row.accrued for row in self.section(name)), ZERO)

    def paid(self, name: str) -> Decimal:
        return sum((row.paid or ZERO for row in self.section(name)), ZERO)

    def difference(self, name: str) -> Decimal:
        return self.accrued(name) - (self.gl_expense if name == EXPENSE else self.gl_income)

    def as_dict(self) -> dict[str, Any]:
        return {
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "book": self.book,
            "by": self.by,
            "rows": [row.as_dict() for row in self.rows],
            "tieout": {
                name: {
                    "accrued": f"{self.accrued(name):.2f}",
                    "gl": f"{(self.gl_expense if name == EXPENSE else self.gl_income):.2f}",
                    "difference": f"{self.difference(name):.2f}",
                    "accounts": [a.code for a in self.accounts.get(name, [])],
                }
                for name in (EXPENSE, INCOME)
            },
        }


def interest_accounts(organisation: Any, loans: list[Any]) -> dict[str, list[Any]]:
    """The GL interest accounts per section (module docstring)."""
    from numo9.finance.credit_accounts import (
        INTEREST_EXPENSE,
        INTEREST_INCOME,
        PENALTY,
        account_for,
    )

    expense: dict[int, Any] = {}
    income: dict[int, Any] = {}
    for loan in loans:
        if loan.interest_account_id is None:
            continue
        (expense if loan.is_borrowed else income)[loan.interest_account_id] = loan.interest_account
    with org_context(organisation):
        for role, target in ((INTEREST_EXPENSE, expense), (PENALTY, expense),
                             (INTEREST_INCOME, income)):  # fmt: skip
            account = account_for(organisation, role)
            if account is not None:
                target[account.pk] = account
    for pk in list(income):
        if pk in expense:
            del income[pk]
    return {
        EXPENSE: sorted(expense.values(), key=lambda a: a.code),
        INCOME: sorted(income.values(), key=lambda a: a.code),
    }


def _document_entries(organisation: Any) -> tuple[set[int], set[int]]:
    """(supplier interest bill journals, customer interest invoice journals)."""
    from numo9.finance.models import SupplierInterest
    from numo9.sales.models import LateFeeCharge

    with org_context(organisation):
        supplier = set(
            SupplierInterest.objects.filter(bill__journal_entry__isnull=False).values_list(
                "bill__journal_entry_id", flat=True
            )
        )
        customer = set(
            LateFeeCharge.objects.filter(fee_invoice__journal_entry__isnull=False).values_list(
                "fee_invoice__journal_entry_id", flat=True
            )
        )
    return supplier, customer


def _paid_by_month(
    loans: list[Any], date_from: dt.date, date_to: dt.date
) -> dict[int, dict[dt.date, Decimal]]:
    from numo9.finance.models import LoanPosting, PostingKind, PostingStatus
    from numo9.ledger.models import JournalStatus

    out: dict[int, dict[dt.date, Decimal]] = defaultdict(dict)
    if not loans:
        return out
    with org_context(loans[0].organisation):
        rows = (
            LoanPosting.objects.filter(
                loan__in=[loan.pk for loan in loans],
                kind__in=(PostingKind.PAYMENT, PostingKind.STATEMENT_INTEREST),
                status=PostingStatus.POSTED,
                entry__status=JournalStatus.POSTED,
                entry__date__gte=date_from,
                entry__date__lte=date_to,
            )
            .annotate(month=TruncMonth("entry__date"))
            .values("loan_id", "month")
            .annotate(total=Sum("interest"))
            .order_by()
        )
        for row in rows:
            month = row["month"]
            month = month.date() if isinstance(month, dt.datetime) else month
            out[row["loan_id"]][month] = Decimal(row["total"] or ZERO)
    return out


def _months(date_from: dt.date, date_to: dt.date) -> list[dt.date]:
    months, day = [], date_from.replace(day=1)
    while day <= date_to:
        months.append(day)
        day = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return months


def interest_report(
    organisation: Any,
    date_from: dt.date,
    date_to: dt.date,
    book: str = "accounting",
    by: str = "loan",
) -> InterestReport:
    """Interest by loan and period in ``book`` (module docstring)."""
    from numo9.ledger.balances import posted_lines, totals

    from .continuity import interest_paid

    if by not in BY:
        raise ValueError(by)
    loans = [loan for loan in report_loans(organisation, date_to) if loan.interest_account_id]
    accounts = interest_accounts(organisation, loans)
    side = {a.pk: EXPENSE for a in accounts[EXPENSE]} | {a.pk: INCOME for a in accounts[INCOME]}
    report = InterestReport(date_from, date_to, book, by, [], accounts=accounts)
    paid = interest_paid(loans, date_from, date_to)
    paid_months = _paid_by_month(loans, date_from, date_to) if by == "month" else {}
    rows: dict[str, InterestRow] = {}
    for loan in loans:
        section = EXPENSE if loan.is_borrowed else INCOME
        row = InterestRow(
            f"loan:{loan.public_id}", loan.label, section, paid=paid.get(loan.pk, ZERO), loan=loan
        )
        if by == "month":
            row.months = {
                month: [ZERO, paid_months.get(loan.pk, {}).get(month, ZERO)]
                for month in _months(date_from, date_to)
            }
        rows[row.key] = row
    labels = {
        SUPPLIER: (_("Supplier interest (credit terms)"), EXPENSE),
        CUSTOMER: (_("Late interest charged to customers"), INCOME),
    }
    for key, (label, section) in labels.items():
        rows[key] = InterestRow(key, str(label), section)
    for section in (EXPENSE, INCOME):
        rows[f"{TAX}:{section}"] = InterestRow(
            f"{TAX}:{section}", str(_("Tax adjustments (K-07)")), section
        )
        rows[f"{OTHER}:{section}"] = InterestRow(
            f"{OTHER}:{section}", str(_("Other entries on interest accounts")), section
        )
    if not side:
        report.rows = [r for r in rows.values() if r.loan is not None]
        return report
    by_public = {str(loan.public_id): loan for loan in loans}
    supplier_entries, customer_entries = _document_entries(organisation)
    with org_context(organisation):
        lines = (
            posted_lines(
                book,
                date_from=date_from,
                date_to=date_to,
                accounts=list(side),
                organisation=organisation,
            )
            .annotate(month=TruncMonth("date"))
            .values(
                "account_id", "entry_id", "entry__source_type", "entry__source_id", "book", "month"
            )  # fmt: skip
            .annotate(debit=Sum("debit"), credit=Sum("credit"))
            .order_by()
        )
        for line in lines:
            section = side[line["account_id"]]
            net = Decimal(line["debit"] or 0) - Decimal(line["credit"] or 0)
            amount = net if section == EXPENSE else -net
            loan = (
                by_public.get(line["entry__source_id"])
                if line["entry__source_type"] == SOURCE_TYPE
                else None
            )
            if loan is not None and loan.interest_account_id == line["account_id"]:
                row = rows[f"loan:{loan.public_id}"]
                if by == "month":
                    month = line["month"]
                    month = month.date() if isinstance(month, dt.datetime) else month
                    row.months.setdefault(month, [ZERO, ZERO])[0] += amount
            elif section == EXPENSE and line["entry_id"] in supplier_entries:
                row = rows[SUPPLIER]
            elif section == INCOME and line["entry_id"] in customer_entries:
                row = rows[CUSTOMER]
            elif line["book"] == "tax":
                row = rows[f"{TAX}:{section}"]
            else:
                row = rows[f"{OTHER}:{section}"]
            row.accrued += amount
        found = totals(
            book, date_from=date_from, as_of=date_to, accounts=list(side), organisation=organisation
        )
    for pk, (debit, credit) in found.items():
        if side[pk] == EXPENSE:
            report.gl_expense += debit - credit
        else:
            report.gl_income += credit - debit
    # Order: loans, then the credit-terms row, tax adjustments and other entries, per section;
    # rows without figures are left out (a loan with a balance but no interest stays: 0.00).
    ordered: list[InterestRow] = []
    for section in (EXPENSE, INCOME):
        for row in rows.values():
            if row.section != section or row.loan is None:
                continue
            if row.accrued or row.paid or row.loan.status == "active":
                ordered.append(row)
        for key in (SUPPLIER if section == EXPENSE else CUSTOMER, f"{TAX}:{section}",
                    f"{OTHER}:{section}"):  # fmt: skip
            row = rows[key]
            if row.accrued:
                ordered.append(row)
    report.rows = ordered
    return report


__all__ = ["BY", "EXPENSE", "INCOME", "InterestReport", "InterestRow", "interest_report"]
