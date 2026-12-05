"""Credit-terms report (FN-05-T06): the FN-04 analytics in one report, in one book, tied to the GL
discount and interest accounts.

``credit_terms_report(organisation, date_from, date_to, book="accounting")`` →
``CreditTermsReport`` with four rows, each from FN-04's own service (nothing is computed twice):

=========================  ===============================================  =====================
row                        documents (FN-04)                                GL accounts
=========================  ===============================================  =====================
discounts received         ``discount_analytics(side="purchase")``:         E-07 purchase
                           captured (count, amount) and missed              discounts + mapped
discounts allowed          ``discount_analytics(side="sales")``             E-07 sales discounts +
                                                                            mapped
interest charged           ``interest_charged`` (customers)                 interest income
interest received          ``interest_received`` (suppliers), of which not  interest expense +
                           deductible                                       penalties
=========================  ===============================================  =====================

Per row: ``amount`` (captured discounts / interest of the posted documents, base currency),
``missed`` (discounts only), ``tax_share`` (the GST/HST/QST part E-07 posted with a discount
because the term reduces the tax — discounts only), ``gl`` — the movement of the row's accounts
in the **book** (credits − debits for discount received and interest income, debits − credits for
discount allowed and interest expense), ``one_book`` — of which lines of that book only (a K-07
tax adjustment in the tax book, an accounting-only entry in the accounting book), and
``difference`` = amount − tax share − (gl − one_book): 0.00 when the books hold exactly what the
documents say; the one-book lines explain the rest of the book's GL (the tax book's interest after
removing not-deductible penalties). Nothing here posts.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

ZERO = Decimal("0.00")
RECEIVED, ALLOWED = "discounts_received", "discounts_allowed"
CHARGED, PAID = "interest_charged", "interest_received"
KEYS = (RECEIVED, ALLOWED, CHARGED, PAID)


@dataclass
class CreditTermsRow:
    key: str
    label: str
    count: int = 0
    amount: Decimal = ZERO
    missed: Decimal | None = None
    missed_count: int | None = None
    tax_share: Decimal = ZERO
    non_deductible: Decimal | None = None
    gl: Decimal = ZERO
    one_book: Decimal = ZERO
    accounts: list[str] = field(default_factory=list)

    @property
    def difference(self) -> Decimal:
        return self.amount - self.tax_share - (self.gl - self.one_book)

    def as_dict(self) -> dict[str, Any]:
        def money(value: Decimal | None) -> str | None:
            return None if value is None else f"{value:.2f}"

        return {
            "key": self.key,
            "label": self.label,
            "count": self.count,
            "amount": money(self.amount),
            "missed": money(self.missed),
            "missed_count": self.missed_count,
            "tax_share": money(self.tax_share),
            "non_deductible": money(self.non_deductible),
            "gl": money(self.gl),
            "one_book": money(self.one_book),
            "difference": money(self.difference),
            "accounts": list(self.accounts),
        }


@dataclass
class CreditTermsReport:
    date_from: dt.date
    date_to: dt.date
    book: str
    rows: list[CreditTermsRow]

    def row(self, key: str) -> CreditTermsRow:
        return next(row for row in self.rows if row.key == key)

    @property
    def captured_share(self) -> Decimal | None:
        """Discounts received captured ÷ (captured + missed) × 100, or None when none offered."""
        row = self.row(RECEIVED)
        offered = row.amount + (row.missed or ZERO)
        return None if offered <= 0 else row.amount * 100 / offered

    def as_dict(self) -> dict[str, Any]:
        share = self.captured_share
        return {
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "book": self.book,
            "rows": [row.as_dict() for row in self.rows],
            "captured_share": None if share is None else f"{share:.1f}",
        }


def _movement(
    organisation: Any, book: str, ids: list[int], start: dt.date, end: dt.date, sign: int
) -> tuple[Decimal, Decimal]:
    """(movement of the accounts in the book, of which one-book lines), signed."""
    from numo9.ledger.balances import totals

    if not ids:
        return ZERO, ZERO
    found = []
    for only in (False, True):
        sums = totals(
            book,
            date_from=start,
            as_of=end,
            accounts=ids,
            organisation=organisation,
            one_book_only=only,
        )
        found.append(sign * sum((d - c for d, c in sums.values()), ZERO))
    return found[0], found[1]


def credit_terms_report(
    organisation: Any, date_from: dt.date, date_to: dt.date, book: str = "accounting"
) -> CreditTermsReport:
    """The four credit-terms rows of the period in ``book`` (module docstring)."""
    from numo9.finance.discount_analytics import (
        PURCHASE,
        SALES,
        _discount_accounts,
        discount_analytics,
    )
    from numo9.finance.interest_analytics import interest_charged, interest_received
    from numo9.ledger.models import Account

    rows: list[CreditTermsRow] = []
    for key, side, label, sign in (
        (RECEIVED, PURCHASE, _("Discounts received (bills)"), -1),
        (ALLOWED, SALES, _("Discounts allowed (invoices)"), 1),
    ):
        found = discount_analytics(organisation, side, date_from, date_to)
        with org_context(organisation):
            ids = _discount_accounts(organisation, side)
            codes = list(Account._base_manager.filter(pk__in=ids).values_list("code", flat=True))
        gl, one_book = _movement(organisation, book, ids, date_from, date_to, sign)
        rows.append(
            CreditTermsRow(
                key,
                str(label),
                count=found.captured_count,
                amount=found.captured,
                missed=found.missed,
                missed_count=found.missed_count,
                tax_share=found.gl_tax_share,
                gl=gl,
                one_book=one_book,
                accounts=sorted(codes),
            )
        )
    for key, label, service, sign in (
        (CHARGED, _("Interest charged to customers"), interest_charged, -1),
        (PAID, _("Interest charged by suppliers"), interest_received, 1),
    ):
        analytics = service(organisation, date_from, date_to)
        with org_context(organisation):
            ids = list(
                Account._base_manager.filter(
                    organisation=organisation,
                    public_id__in=[ref["id"] for ref in analytics.accounts],
                ).values_list("pk", flat=True)
            )
        gl, one_book = _movement(organisation, book, ids, date_from, date_to, sign)
        non_deductible = sum((g.non_deductible for g in analytics.groups), ZERO)
        rows.append(
            CreditTermsRow(
                key,
                str(label),
                count=sum(g.documents for g in analytics.groups),
                amount=analytics.total,
                non_deductible=non_deductible if key == PAID else None,
                gl=gl,
                one_book=one_book,
                accounts=sorted(ref["code"] for ref in analytics.accounts),
            )
        )
    return CreditTermsReport(date_from, date_to, book, rows)


__all__ = ["KEYS", "CreditTermsReport", "CreditTermsRow", "credit_terms_report"]
