"""Aged receivables (K-03-T03) and aged payables (K-03-T04) reports on the K-01 report engine —
one base, the side (``receivables`` / ``payables``) the only difference.

- ``aged_receivables_summary`` — one row per customer with an open balance as at the date: the
  amount in each aging bucket and the total;
- ``aged_receivables_detail`` — per customer, a section with each open document (number, date, due
  date, days) in its bucket's column, then the customer's total;
- ``aged_payables_summary`` / ``aged_payables_detail`` — the same per supplier, from the payables
  open items (``numo9.purchases.open_items``: bills less the holdback still held, payments and
  supplier credits applied as at the date; unused supplier credits negative).

Parameters: ``as_of`` — the as-at date (default today, in the organisation's time zone);
``age_by`` — ``due_date`` / ``invoice_date`` (the aging basis; ``basis`` is the reports' cash /
accrual parameter); ``buckets`` — the bucket edges in days, ``"30,60,90"``. A run that names no
``age_by`` or ``buckets`` takes the organisation's aging settings (K-03-T06, ``org_aging``) —
``30,60,90`` by due date when it has none; the run's parameters answer what was used;
``currency`` (R-02-T11) — ``USD``: only the USD documents, in USD (foreign AR/AP aging in the
document currency); empty: every document in the base currency, a foreign one at its document
rate (``numo9.reports.fx.by_currency``). The figures
come from the open-item query (K-03-T01) through the aging engine (K-03-T02), so **every total is
the sum of the open items**: a customer's row is the sum of its documents, the report's total the
sum of the rows — payments, credits and revisions dated after ``as_at`` don't count.

Columns: one per bucket, then **Total**. Customers are sorted by name; a customer whose open items
net to zero (an invoice and a credit of the same amount) still shows, with its items.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from typing import Any, ClassVar

from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from .aging import BASES, Aging, age, buckets_from, org_aging, parse_edges
from .engine import Column, ParamSpec, ReportDefinition, ReportRow, register
from .open_items import ZERO, Side


class _AgedReport(ReportDefinition):
    side: ClassVar[Side] = "receivables"
    params = (
        ParamSpec("as_of", "date"),
        ParamSpec("age_by", "choice", None, BASES),
        ParamSpec("buckets", "text", None),
        # R-02-T11: one currency's documents in that currency; empty: all, in the base currency
        ParamSpec("currency", "text", None),
    )

    def clean_params(self, raw: Any) -> dict[str, Any]:
        params = super().clean_params(raw)
        if params["currency"]:
            params["currency"] = str(params["currency"]).strip().upper()
        if params["buckets"]:
            params["buckets"] = ",".join(str(edge) for edge in parse_edges(params["buckets"]))
        return params

    def columns(self, params: dict[str, Any]) -> list[Column]:
        buckets = buckets_from(parse_edges(params["buckets"]))
        return [*(Column(b.key, b.label) for b in buckets), Column("total", str(_("Total")))]

    def query(self, organisation: Any, params: dict[str, Any]) -> dict[str, Any]:
        from numo9.contacts.models import Contact, organisation_today

        as_at = params.get("as_of") or organisation_today(organisation)
        params["as_of"] = as_at
        edges, basis = org_aging(organisation)
        if not params.get("buckets"):
            params["buckets"] = ",".join(str(edge) for edge in edges)
        if not params.get("age_by"):
            params["age_by"] = basis
        from numo9.currencies.rates import base_currency

        from .fx import by_currency
        from .open_items import open_items

        items = by_currency(
            open_items(organisation, self.side, as_at),
            params.get("currency") or "",
            base_currency(organisation),
        )
        aging = age(items, as_at, params["age_by"], buckets_from(parse_edges(params["buckets"])))
        names = dict(
            Contact._base_manager.filter(pk__in=list(aging.rows)).values_list("pk", "display_name")
        )
        publics = dict(
            Contact._base_manager.filter(pk__in=list(aging.rows)).values_list("pk", "public_id")
        )
        return {"aging": aging, "names": names, "publics": publics}

    @staticmethod
    def _values(aging: Aging, amounts: dict[str, Decimal]) -> list[Decimal | None]:
        values: list[Decimal | None] = [amounts.get(b.key, ZERO) for b in aging.buckets]
        values.append(sum((amounts.get(b.key, ZERO) for b in aging.buckets), ZERO))
        return values

    @staticmethod
    def _order(data: dict[str, Any]) -> list[int]:
        names: dict[int, str] = data["names"]
        return sorted(data["aging"].rows, key=lambda pk: (names.get(pk, "").lower(), pk))

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        width = len(self.columns(params))
        sums = [ZERO] * width
        for row in rows:
            if row.key.startswith(("contact:", "contact-total:")):
                for i, value in enumerate(row.values):
                    sums[i] += value or ZERO
        return [ReportRow("total", str(_("Total")), "total", list(sums))]


class _Summary(_AgedReport):
    def rows(self, data: dict[str, Any], params: dict[str, Any]) -> list[ReportRow]:
        aging: Aging = data["aging"]
        return [
            ReportRow(
                f"contact:{data['publics'][pk]}",
                data["names"].get(pk, ""),
                values=self._values(aging, aging.rows[pk].amounts),
            )
            for pk in self._order(data)
        ]


class _Detail(_AgedReport):
    def rows(self, data: dict[str, Any], params: dict[str, Any]) -> list[ReportRow]:
        from numo9.documents.formatting import format_date

        aging: Aging = data["aging"]
        keys = [b.key for b in aging.buckets]
        out: list[ReportRow] = []
        for pk in self._order(data):
            row = aging.rows[pk]
            public = data["publics"][pk]
            out.append(ReportRow(f"section:{public}", data["names"].get(pk, ""), "section"))
            ordered = sorted(
                row.items, key=lambda a: (a.item.due_date or a.item.date, a.item.date, a.item.ref)
            )
            for aged in ordered:
                item = aged.item
                parts = [item.document, format_date(item.date)]
                if item.due_date:
                    parts.append(_("due %(date)s") % {"date": format_date(item.due_date)})
                if aged.days > 0:
                    parts.append(_("%(days)s days") % {"days": aged.days})
                values: list[Decimal | None] = [
                    item.outstanding if key == aged.bucket else None for key in keys
                ]
                values.append(item.outstanding)
                out.append(ReportRow(f"item:{item.ref}", " · ".join(parts), values=values, level=1))
            out.append(
                ReportRow(
                    f"contact-total:{public}",
                    _("Total %(contact)s") % {"contact": data["names"].get(pk, "")},
                    "total",
                    self._values(aging, row.amounts),
                    level=1,
                )
            )
        return out


@register
class AgedReceivablesSummary(_Summary):
    id = "aged_receivables_summary"
    slug = "aged-receivables-summary"
    name = _lazy("Aged receivables summary")
    description = _lazy(
        "What each customer owes on a date, split by how long it has been due: current, 1–30, "
        "31–60, 61–90 and over 90 days."
    )
    category = "sales"
    side = "receivables"
    keywords = (_lazy("aged debtors"), _lazy("AR aging"), "comptes clients chronologiques")


@register
class AgedReceivablesDetail(_Detail):
    id = "aged_receivables_detail"
    slug = "aged-receivables-detail"
    name = _lazy("Aged receivables detail")
    description = _lazy(
        "Each customer's open invoices, credit notes and prepayments on a date, in their aging "
        "bucket."
    )
    category = "sales"
    side = "receivables"
    keywords = (_lazy("aged debtors"), _lazy("AR aging detail"), _lazy("open invoices"))


@register
class AgedPayablesSummary(_Summary):
    id = "aged_payables_summary"
    slug = "aged-payables-summary"
    name = _lazy("Aged payables summary")
    description = _lazy(
        "What the organisation owes each supplier on a date, split by how long it has been due: "
        "current, 1–30, 31–60, 61–90 and over 90 days."
    )
    category = "purchases"
    side = "payables"
    keywords = (_lazy("aged creditors"), _lazy("AP aging"), "comptes fournisseurs chronologiques")


@register
class AgedPayablesDetail(_Detail):
    id = "aged_payables_detail"
    slug = "aged-payables-detail"
    name = _lazy("Aged payables detail")
    description = _lazy(
        "Each supplier's open bills and unused supplier credits on a date, in their aging bucket."
    )
    category = "purchases"
    side = "payables"
    keywords = (_lazy("aged creditors"), _lazy("AP aging detail"), _lazy("open bills"))
