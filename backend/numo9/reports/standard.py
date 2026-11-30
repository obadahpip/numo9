"""The standard reports (K-01-T02 registers the first two; K-02… add the statements).

- ``trial_balance`` — every account's debit or credit balance in one book as at a date
  (C-02-T11 ``trial_balance``), with the totals of both columns; with a ``date_from`` (K-02-T06)
  the **opening / movement / closing** debit and credit of each account for the period, sorted by
  code, each pair of columns totalling equal;
- ``account_activity`` — for a period, each account's debits, credits and net movement in one
  book, from posted lines; accounts without activity are left out.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext_lazy as _

from .engine import Column, ParamSpec, ReportDefinition, ReportRow, register

BOOKS = ("accounting", "tax")
BOOKS_SIDE_BY_SIDE = (*BOOKS, "side_by_side")
ZERO = Decimal("0.00")


@register
class TrialBalanceReport(ReportDefinition):
    id = "trial_balance"
    cacheable = True  # K-07-T13
    side_by_side = True  # K-07-T14
    slug = "trial-balance"
    name = _("Trial balance")
    description = _("Every account's debit or credit balance on a date, in one book.")
    category = "financial"
    keywords = (_("TB"), _("balances"), "balance de vérification")
    params = (
        ParamSpec("as_of", "date"),
        ParamSpec("book", "choice", "accounting", BOOKS_SIDE_BY_SIDE),
        ParamSpec("date_from", "date"),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        if params.get("date_from"):
            return [
                Column("opening_debit", str(_("Opening debit"))),
                Column("opening_credit", str(_("Opening credit"))),
                Column("movement_debit", str(_("Debits"))),
                Column("movement_credit", str(_("Credits"))),
                Column("closing_debit", str(_("Closing debit"))),
                Column("closing_credit", str(_("Closing credit"))),
            ]
        return [Column("debit", str(_("Debit"))), Column("credit", str(_("Credit")))]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        if params.get("date_from"):
            return self._periodic(params)
        from numo9.ledger.trial_balance import trial_balance

        return trial_balance(params["book"], as_of=params["as_of"])

    @staticmethod
    def _end(params: dict[str, Any]) -> dt.date:
        from django.utils import timezone

        return params.get("as_of") or timezone.localdate()

    def _periodic(self, params: dict[str, Any]) -> list[tuple[Any, list[Decimal]]]:
        from numo9.ledger.balances import totals
        from numo9.ledger.models import Account

        from .aggregation import balances_at

        start: dt.date = params["date_from"]
        end = self._end(params)
        opening = balances_at([start - dt.timedelta(days=1)], book=params["book"])
        moves = totals(params["book"], date_from=start, as_of=end)
        ids = set(moves) | {pk for pk, (value,) in opening.items() if value}
        out = []
        for account in Account.objects.filter(pk__in=ids).order_by("code"):
            before = opening.get(account.pk, [ZERO])[0]
            debit, credit = moves.get(account.pk, (ZERO, ZERO))
            after = before + debit - credit
            out.append(
                (
                    account,
                    [
                        max(before, ZERO),
                        max(-before, ZERO),
                        debit,
                        credit,
                        max(after, ZERO),
                        max(-after, ZERO),
                    ],
                )
            )
        return out

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        if params.get("date_from"):
            return [
                ReportRow(
                    key=f"account:{account.code}",
                    label=f"{account.code} · {account.name}",
                    values=[v or None for v in values],
                    drill={
                        "account": account.code,
                        "book": params["book"],
                        "from": params["date_from"],
                        "to": self._end(params),
                    },
                )
                for account, values in data
            ]
        return [
            ReportRow(
                key=f"account:{row.code}",
                label=f"{row.code} · {row.name}",
                values=[row.debit_balance or None, row.credit_balance or None],
                drill={"account": row.code, "book": params["book"], "to": params["as_of"]},
            )
            for row in data.rows
            if row.balance != 0
        ]

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        width = 6 if params.get("date_from") else 2
        sums = [sum((r.values[i] or ZERO for r in rows), ZERO) for i in range(width)]
        return [ReportRow("total", str(_("Total")), "total", list(sums))]


@register
class AccountActivityReport(ReportDefinition):
    id = "account_activity"
    slug = "account-activity"
    name = _("Account activity")
    description = _("Debits, credits and net movement of each account for a period.")
    category = "financial"
    keywords = (_("movements"), _("account summary"), "mouvements")
    params = (
        ParamSpec("date_from", "date", required=True),
        ParamSpec("date_to", "date", required=True),
        ParamSpec("book", "choice", "accounting", BOOKS),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [
            Column("debit", str(_("Debits"))),
            Column("credit", str(_("Credits"))),
            Column("net", str(_("Net movement"))),
        ]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        from numo9.ledger.balances import totals
        from numo9.ledger.models import Account

        start: dt.date = params["date_from"]
        end: dt.date = params["date_to"]
        by_account = {
            pk: {"account_id": pk, "debit": debit, "credit": credit}
            for pk, (debit, credit) in totals(params["book"], date_from=start, as_of=end).items()
        }
        accounts = Account.objects.filter(pk__in=by_account).order_by("code")
        return [(account, by_account[account.pk]) for account in accounts]

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        return [
            ReportRow(
                key=f"account:{account.code}",
                label=f"{account.code} · {account.name}",
                values=[sums["debit"], sums["credit"], sums["debit"] - sums["credit"]],
                drill={
                    "account": account.code,
                    "book": params["book"],
                    "from": params["date_from"],
                    "to": params["date_to"],
                },
            )
            for account, sums in data
        ]

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        sums = [sum((r.values[i] or ZERO for r in rows), ZERO) for i in range(3)]
        return [ReportRow("total", str(_("Total")), "total", list(sums))]
