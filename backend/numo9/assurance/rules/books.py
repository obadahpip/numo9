"""Two-book rules (K-07-T21, ADR-0008 §2): the exceptions engine watches the two books.

**BOOKS_OUT_OF_BALANCE** — over the financial year to date, a book's trial balance isn't zero or
the Book Reconciliation (K-07-T11) doesn't net to 0.00 against the two income statements: the
books drifted (the same check as the release gate ``manage.py tieout_books``). One finding per
organisation, critical.

**TAX_LINE_NO_CATEGORY** — a posted journal has a tax-only line (``book = tax``) on a revenue or
expense account without a tax adjustment category (K-07-T04): the Schedule 1 reconciliation
(K-07-T12) can only list it as "Tax-only entries (no category)". Lines posted before the category
became required, imports and system postings are what it finds. One finding per journal.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy

from numo9.ledger.models import AccountType, Book, JournalLine, JournalStatus

from ..models import Severity
from .base import Context, Hit, Rule, register
from .common import ZERO, Numbers, entry_hit
from .setup import ORG

PL_TYPES = (AccountType.REVENUE, AccountType.EXPENSE)


def _year(ctx: Context) -> tuple[Any, Any]:
    from numo9.orgsettings.service import get_settings
    from numo9.reports.parameters import resolve_range

    span = resolve_range("this_financial_year", ctx.today, get_settings(ctx.organisation))
    return span.start, min(span.end, ctx.today)


@register
class BooksOutOfBalance(Rule):
    code = "BOOKS_OUT_OF_BALANCE"
    name = gettext_lazy("Books out of balance")
    description = gettext_lazy(
        "The accounting and tax books don't reconcile: a book's trial balance isn't zero, or "
        "accounting net income plus the adjustments isn't tax net income."
    )
    explanation = gettext_lazy(
        "From %(date_from)s to %(date_to)s the books differ by %(difference)s that no "
        "accounting-only or tax-only entry explains. Open the book reconciliation to find the "
        "journal."
    )
    default_severity = Severity.CRITICAL
    money_keys = ("difference",)
    date_keys = ("date_from", "date_to")

    def evaluate(self, ctx: Context) -> Iterable[Hit]:
        from numo9.ledger import balances
        from numo9.reports.book_reconciliation import book_reconciliation

        start, end = _year(ctx)
        drift = sum(
            (
                abs(sum(balances.balances(book, as_of=end).values(), ZERO))
                for book in balances.BOOKS
            ),
            ZERO,
        )
        result = book_reconciliation(ctx.organisation, date_from=start, date_to=end)
        drift += abs(result.summary.difference) + sum(
            (abs(row.difference) for row in result.drift), ZERO
        )
        if drift == ZERO:
            return
        organisation = ctx.organisation
        yield Hit(
            ORG,
            str(organisation.public_id),
            organisation.name,
            drift,
            {
                "date_from": start.isoformat(),
                "date_to": end.isoformat(),
                "difference": f"{drift:.2f}",
                "accounts": [row.account.code for row in result.drift],
            },
        )


@register
class TaxLineNoCategory(Rule):
    code = "TAX_LINE_NO_CATEGORY"
    name = gettext_lazy("Tax-only line without a category")
    description = gettext_lazy(
        "A posted journal changes revenue or expenses in the tax book only without saying which "
        "Schedule 1 line the difference goes on."
    )
    explanation = gettext_lazy(
        "%(journal)s (%(date)s) has %(lines)s tax-only line(s) on revenue or expense accounts "
        "without a tax adjustment category (%(accounts)s). Reverse it and post it again as a tax "
        "adjustment with its category, so Schedule 1 shows it on the right line."
    )
    default_severity = Severity.WARNING
    incremental = True
    money_keys = ()
    date_keys = ("date",)

    def covers(self, ctx: Context, finding: Any) -> bool:
        return ctx.scope is None or finding.subject_id in ctx.scope.entries

    def evaluate(self, ctx: Context) -> Iterable[Hit]:
        lines = JournalLine.objects.filter(
            book=Book.TAX,
            tax_category__isnull=True,
            account__type__in=PL_TYPES,
            entry__status=JournalStatus.POSTED,
            entry__reversal_of__isnull=True,
        )
        if ctx.scope is not None:
            lines = lines.filter(entry__public_id__in=sorted(ctx.scope.entries))
        grouped: dict[int, dict[str, Any]] = {}
        for line in lines.select_related("entry", "account").order_by("entry__date", "entry_id"):
            row = grouped.setdefault(
                line.entry_id, {"entry": line.entry, "count": 0, "accounts": [], "amount": ZERO}
            )
            row["count"] += 1
            if line.account.code not in row["accounts"]:
                row["accounts"].append(line.account.code)
            row["amount"] += line.debit + line.credit
        numbers = Numbers(ctx.organisation)
        for row in grouped.values():
            yield entry_hit(
                row["entry"],
                numbers,
                Decimal(row["amount"]),
                lines=row["count"],
                accounts=", ".join(row["accounts"]),
            )
