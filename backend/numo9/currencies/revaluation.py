"""Unrealised exchange revaluation (R-02-T07): preview, post, automatic reversal next period.

At a period end the foreign-currency items still open are restated at the rate of that day:

- **receivables and payables** — the AR and AP control accounts' lines in a foreign currency,
  per contact and currency (invoices, payments, credits, credit notes and earlier exchange
  journals: every line keeps its currency, R-02-T01);
- **bank balances** — the ledger lines of a foreign-currency bank account in its currency
  (R-02-T06; an exchange clearing account nets to zero and has nothing to revalue).

For each group: the foreign balance (Σ ``foreign_amount``), the CAD it carries (Σ debit − credit)
and the CAD it is worth at the rate of the date (``to_base(foreign, rate)``); the difference is
the **unrealised** gain or loss. ``preview(organisation, date)`` lists the rows (what the wizard
shows); ``post_revaluation(organisation, date, user)`` posts exactly those rows as one journal —
type Adjustment, journal type **Adjusting**, dated ``date``, each row's account (with its contact
and currency, foreign amount 0: only CAD moves) against the FX gain or loss account — with
``auto_reverse_on`` = **day 1 of the next month**: the C-03 job (``ledger.reversals``) posts the
reversal by itself that day, so next period starts again from the booked rates and the gain or
loss is realised only on settlement (R-02-T04). A date that already has a posted revaluation is
refused (``currencies.revaluation.exists``); nothing to adjust is refused
(``currencies.revaluation.nothing``). Lock dates and closed periods apply as to any journal.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Q, Sum
from django.utils.translation import gettext as _

from numo9.ledger.models import (
    LOCKED_STATUSES,
    Account,
    Book,
    JournalCategory,
    JournalLine,
    JournalStatus,
    JournalType,
    LedgerError,
    SystemRole,
)
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context

from .conversion import fx_account, to_base
from .models import FxRevaluation
from .rates import RateMissing, base_currency, resolve_rate

ZERO = Decimal("0.00")
SOURCE_TYPE = "currencies.revaluation"
RECEIVABLE, PAYABLE, BANK = "receivable", "payable", "bank"


class RevaluationRefused(LedgerError):
    """A revaluation the rules refuse (``code`` names the rule)."""


@dataclass(frozen=True)
class Row:
    kind: str  # receivable / payable / bank
    account: Account
    contact: Any
    currency: str
    foreign: Decimal  # the open balance in the currency
    carried: Decimal  # the CAD it is booked at
    rate: Decimal
    revalued: Decimal  # the CAD it is worth at the rate of the date

    @property
    def adjustment(self) -> Decimal:
        """Unrealised gain (+) or loss (−) — the sign of an asset's increase; a payable's
        (credit) balance growing in CAD is a loss."""
        return self.revalued - self.carried

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "account": {
                "id": str(self.account.public_id),
                "code": self.account.code,
                "name": self.account.name,
            },
            "contact": None
            if self.contact is None
            else {"id": str(self.contact.public_id), "name": self.contact.display_name},
            "currency": self.currency,
            "foreign_balance": f"{self.foreign:.2f}",
            "carried": f"{self.carried:.2f}",
            "rate": str(self.rate),
            "revalued": f"{self.revalued:.2f}",
            "adjustment": f"{self.adjustment:.2f}",
        }


def next_period(date: dt.date) -> dt.date:
    """Day 1 of the month after ``date``."""
    return (date.replace(day=1) + dt.timedelta(days=32)).replace(day=1)


def _lines(date: dt.date, base: str) -> Any:
    return JournalLine.objects.filter(
        entry__status__in=sorted(LOCKED_STATUSES),
        book__in=(Book.BOTH, Book.ACCOUNTING),
        date__lte=date,
        currency__isnull=False,
    ).exclude(currency=base)


def preview(organisation: Any, date: dt.date) -> list[Row]:
    """The rows a revaluation at ``date`` posts (module docstring)."""
    from numo9.banking.models import BankAccount
    from numo9.contacts.models import Contact

    base = base_currency(organisation)
    rows: list[Row] = []
    rates: dict[str, Decimal] = {}

    def rate_of(currency: str) -> Decimal:
        if currency not in rates:
            try:
                rates[currency] = resolve_rate(organisation, currency, date).rate
            except RateMissing as error:
                raise RevaluationRefused(
                    " ".join(error.messages), code="currencies.rate.missing"
                ) from None
        return rates[currency]

    with org_context(organisation):
        lines = _lines(date, base)
        controls = {
            account.pk: account
            for account in Account.objects.filter(system_role__in=(SystemRole.AR, SystemRole.AP))
        }
        grouped = (
            lines.filter(account_id__in=list(controls))
            .values("account_id", "contact_id", "currency")
            .annotate(debit=Sum("debit"), credit=Sum("credit"), foreign=Sum("foreign_amount"))
            .order_by("account_id", "currency", "contact_id")
        )
        contacts = {
            c.pk: c
            for c in Contact._base_manager.filter(
                organisation=organisation, pk__in={g["contact_id"] for g in grouped}
            )
        }
        for group in grouped:
            account = controls[group["account_id"]]
            rows.append(
                _row(
                    RECEIVABLE if account.system_role == SystemRole.AR else PAYABLE,
                    account,
                    contacts.get(group["contact_id"]),
                    group,
                    rate_of(group["currency"]),
                )
            )
        banks = {
            bank.gl_account_id: bank
            for bank in BankAccount.objects.select_related("gl_account")
            .filter(deleted_at__isnull=True)
            .exclude(currency=base)
        }
        held = Q()
        for account_id, bank in banks.items():
            held |= Q(account_id=account_id, currency=bank.currency.upper())
        if banks:
            for group in (
                lines.filter(held)
                .values("account_id", "currency")
                .annotate(debit=Sum("debit"), credit=Sum("credit"), foreign=Sum("foreign_amount"))
                .order_by("account_id")
            ):
                bank = banks[group["account_id"]]
                rows.append(_row(BANK, bank.gl_account, None, group, rate_of(group["currency"])))
    return [row for row in rows if row.adjustment]


def _row(kind: str, account: Account, contact: Any, group: dict[str, Any], rate: Decimal) -> Row:
    foreign = Decimal(group["foreign"] or 0)
    return Row(
        kind=kind,
        account=account,
        contact=contact,
        currency=group["currency"],
        foreign=foreign,
        carried=Decimal(group["debit"] or 0) - Decimal(group["credit"] or 0),
        rate=rate,
        revalued=to_base(foreign, rate),
    )


def journal_lines(organisation: Any, rows: list[Row], date: dt.date) -> list[LineSpec]:
    lines: list[LineSpec] = []
    for row in rows:
        amount = row.adjustment
        lines.append(
            LineSpec(
                row.account,
                debit=amount if amount > 0 else ZERO,
                credit=-amount if amount < 0 else ZERO,
                contact=row.contact,
                currency=row.currency,
                foreign_amount=ZERO,
                exchange_rate=row.rate,
                description=_("Unrealised exchange: %(currency)s %(balance)s at %(rate)s")
                % {"currency": row.currency, "balance": f"{row.foreign:,.2f}", "rate": row.rate},
            )
        )
    total = sum((row.adjustment for row in rows), ZERO)
    if total:
        lines.append(
            LineSpec(
                fx_account(organisation),
                debit=-total if total < 0 else ZERO,
                credit=total if total > 0 else ZERO,
                description=_("Unrealised exchange gain or loss at %(date)s")
                % {"date": date.isoformat()},
            )
        )
    return lines


def posted_on(organisation: Any, date: dt.date) -> FxRevaluation | None:
    """The revaluation of ``date`` that stands: its journal still posted, or reversed by its
    own automatic reversal (dated ``reverse_on``). One reversed by hand on another date was
    undone: the date may be revalued again."""
    with org_context(organisation):
        candidates: list[FxRevaluation] = list(
            FxRevaluation.objects.filter(date=date).select_related("journal_entry")
        )
        for found in candidates:
            entry = found.journal_entry
            if entry.status == JournalStatus.POSTED:
                return found
            reversal = getattr(entry, "reversed_by", None)
            if reversal is not None and reversal.date == found.reverse_on:
                return found
    return None


def post_revaluation(organisation: Any, date: dt.date, user: Any = None) -> FxRevaluation:
    """Post the revaluation of ``date`` (module docstring)."""
    from numo9.ledger.services import post_journal

    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(organisation), transaction.atomic():
        if posted_on(organisation, date) is not None:
            raise RevaluationRefused(
                _("The exchange revaluation of %(date)s is already posted.")
                % {"date": date.isoformat()},
                code="currencies.revaluation.exists",
            )
        rows = preview(organisation, date)
        if not rows:
            raise RevaluationRefused(
                _("Nothing to revalue on %(date)s: no open foreign-currency balance changed.")
                % {"date": date.isoformat()},
                code="currencies.revaluation.nothing",
            )
        revaluation = FxRevaluation(
            organisation=organisation,
            date=date,
            reverse_on=next_period(date),
            rows=[row.as_dict() for row in rows],
            total=sum((row.adjustment for row in rows), ZERO),
            created_by=person,
        )
        revaluation.journal_entry = post_journal(
            JournalSpec(
                date=date,
                lines=journal_lines(organisation, rows, date),
                type=JournalType.ADJUSTMENT,
                journal_type=JournalCategory.ADJUSTING,
                auto_reverse_on=revaluation.reverse_on,
                narration=_("Unrealised exchange revaluation at %(date)s")
                % {"date": date.isoformat()},
                source_type=SOURCE_TYPE,
                source_id=str(revaluation.public_id),
            ),
            organisation=organisation,
            user=person,
        )
        revaluation.save()
        return revaluation
