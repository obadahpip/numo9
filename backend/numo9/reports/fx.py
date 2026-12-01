"""Foreign-currency reports (R-02-T11).

**FX gain / loss** (``fx_gain_loss``) — the foreign exchange gain or loss account (4520) for a
period, in the book asked (accounting by default), split into **realised** (settlements:
payments received, bill payments, credits and credit notes applied, refunds —
R-02-T04/T05/T08) and **unrealised** (period-end revaluations and their automatic reversals —
R-02-T07), with one row per journal under each. Amounts are gains positive (credits − debits on
the account); the total is the account's movement in the period.

**Aged receivables / payables by currency** — ``by_currency(items, currency, base)`` for the
aged reports' ``currency`` parameter: a code keeps only that currency's documents, **in that
currency** (the open USD invoices, credits and credit notes, so the USD aging is the sum of the
open USD documents); no code shows every document in the base currency, a foreign one at the
CAD its document rate gives (``to_base(outstanding, rate)``) — never USD added to CAD.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Iterable, Sequence
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from .engine import Column, ParamSpec, ReportDefinition, ReportRow, register
from .open_items import ZERO, OpenDocument

#: The source of a journal that recognises unrealised exchange (a revaluation and its reversal).
UNREALISED_SOURCES = ("currencies.revaluation",)


def _rates(items: Iterable[OpenDocument]) -> dict[str, Decimal]:
    """Document rate by public id, for the foreign open items."""
    from numo9.purchases.models import Bill, SupplierCredit
    from numo9.sales.models import CreditNote, CustomerCredit, Invoice

    models = {
        "invoice": Invoice,
        "credit_note": CreditNote,
        "bill": Bill,
        "supplier_credit": SupplierCredit,
    }
    wanted: dict[Any, list[str]] = {}
    for item in items:
        model = models.get(item.kind, CustomerCredit)
        wanted.setdefault(model, []).append(item.ref)
    found: dict[str, Decimal] = {}
    for model, refs in wanted.items():
        for public_id, rate in model._base_manager.filter(public_id__in=refs).values_list(
            "public_id", "exchange_rate"
        ):
            found[str(public_id)] = Decimal(rate or 1)
    return found


def by_currency(items: Sequence[OpenDocument], currency: str, base: str) -> list[OpenDocument]:
    """The open items of one currency in that currency, or all of them in the base currency
    (module docstring)."""
    from numo9.currencies.conversion import to_base

    code = (currency or "").upper()
    if code:
        return [item for item in items if (item.currency or base).upper() == code]
    foreign = [item for item in items if (item.currency or base).upper() != base.upper()]
    if not foreign:
        return list(items)
    rates = _rates(foreign)
    out: list[OpenDocument] = []
    for item in items:
        if (item.currency or base).upper() == base.upper():
            out.append(item)
            continue
        rate = rates.get(str(item.ref), Decimal(1))
        out.append(
            dataclasses.replace(
                item,
                original=to_base(item.original, rate),
                outstanding=to_base(item.outstanding, rate),
                currency=base,
            )
        )
    return out


@register
class FxGainLossReport(ReportDefinition):
    id = "fx_gain_loss"
    slug = "fx-gain-loss"
    name = _lazy("Foreign exchange gain or loss")
    description = _lazy(
        "Realised gains and losses on settled foreign-currency documents and unrealised ones "
        "from period-end revaluations, journal by journal."
    )
    category = "financial"
    keywords = (_lazy("FX"), _lazy("exchange"), _lazy("currency gain"), "gain ou perte de change")
    params = (
        ParamSpec("date_from", "date", required=True),
        ParamSpec("date_to", "date", required=True),
        ParamSpec("book", "choice", "accounting", ("accounting", "tax")),
    )

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [Column("amount", str(_("Gain (loss)")))]

    def query(self, organisation: Any, params: dict[str, Any]) -> dict[str, list[Any]]:
        from numo9.ledger.balances import line_books
        from numo9.ledger.models import LOCKED_STATUSES, JournalLine, SystemRole

        rows = (
            JournalLine.objects.filter(
                account__system_role=SystemRole.FX_GAIN_LOSS,
                entry__status__in=sorted(LOCKED_STATUSES),
                book__in=line_books(params["book"]),
                date__gte=params["date_from"],
                date__lte=params["date_to"],
            )
            .values(
                "entry_id",
                "entry__number",
                "entry__date",
                "entry__narration",
                "entry__source_type",
            )
            .annotate(debit=Sum("debit"), credit=Sum("credit"))
            .order_by("entry__date", "entry__number", "entry_id")
        )
        found: dict[str, list[Any]] = {"realised": [], "unrealised": []}
        for row in rows:
            key = "unrealised" if row["entry__source_type"] in UNREALISED_SOURCES else "realised"
            found[key].append(row)
        return found

    def rows(self, data: dict[str, list[Any]], params: dict[str, Any]) -> list[ReportRow]:
        from numo9.documents.formatting import format_date

        out: list[ReportRow] = []
        labels = {
            "realised": _("Realised gain (loss)"),
            "unrealised": _("Unrealised gain (loss)"),
        }
        for key in ("realised", "unrealised"):
            out.append(ReportRow(f"section:{key}", labels[key], "section"))
            subtotal = ZERO
            for row in data[key]:
                amount = Decimal(row["credit"] or 0) - Decimal(row["debit"] or 0)
                subtotal += amount
                title = " · ".join(
                    part
                    for part in (
                        _("Journal %(number)s") % {"number": row["entry__number"]}
                        if row["entry__number"]
                        else "",
                        format_date(row["entry__date"]),
                        row["entry__narration"] or "",
                    )
                    if part
                )
                out.append(ReportRow(f"journal:{row['entry_id']}", title, values=[amount], level=1))
            out.append(
                ReportRow(
                    f"{key}-total",
                    _("Total %(what)s") % {"what": labels[key]},
                    "total",
                    [subtotal],
                    level=1,
                )
            )
        return out

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        total = sum(
            (r.values[0] or ZERO for r in rows if r.key in ("realised-total", "unrealised-total")),
            ZERO,
        )
        return [ReportRow("total", _("Net exchange gain (loss)"), "total", [total])]
