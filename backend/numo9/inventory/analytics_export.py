"""The lines behind an analytics figure (H-09-T08; EXTRA X11 — every analytics widget exports the
exact rows behind it).

``fact_lines(organisation, query, item_ids)`` → the ``SalesItemFact`` rows of the period and
filters of a ranking for the given items: date, kind, document (type, number, link), customer,
item, location, quantity, revenue, COGS and margin (n/a for items without cost) — in date order.
Their sums per item are the ranking's figures, so an export of the rows of the items a widget
shows sums to the widget. ``to_csv`` / ``to_xlsx`` write them (UTF-8 CSV with a BOM, like the
other exports; XLSX with number formats).
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from django.db.models import Q
from django.utils.translation import gettext as _

from .analytics_models import FactDocument, FactKind, SalesItemFact
from .analytics_rankings import COSTED_TYPE, RankingQuery

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_TYPE = "text/csv; charset=utf-8"


def facts_for(organisation: Any, query: RankingQuery, item_ids: Iterable[int] | None = None) -> Any:
    """The fact rows a ranking reads (the same period and filters), optionally for some items."""
    rows = SalesItemFact._base_manager.filter(
        organisation_id=organisation.pk, date__gte=query.date_from, date__lte=query.date_to
    )
    if item_ids is not None:
        rows = rows.filter(item_id__in=list(item_ids))
    if query.category_id is not None:
        from numo9.items.models import ItemCategory

        root = ItemCategory._base_manager.filter(
            organisation_id=organisation.pk, pk=query.category_id
        ).first()
        rows = rows.filter(
            Q(category__path__startswith=root.path) if root is not None else Q(pk__in=[])
        )
    for field, value in (
        ("location_id", query.location_id),
        ("customer_id", query.customer_id),
        ("price_list_id", query.price_list_id),
        ("item__type", query.item_type),
    ):
        if value is not None:
            rows = rows.filter(**{field: value})
    return rows


def _href(organisation: Any, document_type: str, document_id: Any) -> str:
    kind = "invoices" if document_type == FactDocument.INVOICE else "credit-notes"
    return f"/o/{organisation.public_id}/sales/{kind}/{document_id}"


def fact_lines(
    organisation: Any, query: RankingQuery, item_ids: Iterable[int] | None = None
) -> list[dict[str, Any]]:
    rows = (
        facts_for(organisation, query, item_ids)
        .select_related("item", "customer", "location")
        .order_by("date", "document_number", "id")
    )
    out: list[dict[str, Any]] = []
    for row in rows:
        costed = row.item.type == COSTED_TYPE
        revenue, cogs = Decimal(row.revenue_base), Decimal(row.cogs_base)
        out.append(
            {
                "date": row.date,
                "kind": row.kind,
                "kind_label": str(FactKind(row.kind).label),
                "document_type": row.document_type,
                "document_id": str(row.document_id),
                "document_number": row.document_number,
                "href": _href(organisation, row.document_type, row.document_id),
                "customer": {
                    "id": str(row.customer.public_id),
                    "name": row.customer.display_name,
                },
                "item": {
                    "id": str(row.item.public_id),
                    "code": row.item.code,
                    "name": row.item.name,
                },
                "location": row.location.code if row.location is not None else "",
                "qty": Decimal(row.qty_base),
                "revenue": revenue,
                "cogs": cogs if costed else None,
                "margin": revenue - cogs if costed else None,
            }
        )
    return out


def _headers() -> list[str]:
    return [
        _("Date"),
        _("Kind"),
        _("Document"),
        _("Customer"),
        _("Item code"),
        _("Item"),
        _("Location"),
        _("Quantity"),
        _("Revenue"),
        _("COGS"),
        _("Margin"),
    ]


def _cells(line: dict[str, Any]) -> list[Any]:
    return [
        line["date"],
        line["kind_label"],
        line["document_number"],
        line["customer"]["name"],
        line["item"]["code"],
        line["item"]["name"],
        line["location"],
        line["qty"],
        line["revenue"],
        line["cogs"],
        line["margin"],
    ]


def to_csv(lines: list[dict[str, Any]]) -> bytes:
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(_headers())
    for line in lines:
        writer.writerow(
            [
                "n/a" if cell is None else cell.isoformat() if hasattr(cell, "isoformat") else cell
                for cell in _cells(line)
            ]
        )
    return ("﻿" + text.getvalue()).encode()


def to_xlsx(lines: list[dict[str, Any]], title: str) -> bytes:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = _("Lines")[:31]
    sheet.append(_headers())
    for number, line in enumerate(lines, start=2):
        sheet.append(
            [
                float(cell) if isinstance(cell, Decimal) else ("n/a" if cell is None else cell)
                for cell in _cells(line)
            ]
        )
        for column in (9, 10, 11):
            sheet.cell(row=number, column=column).number_format = "#,##0.00"
    sheet.freeze_panes = "A2"
    about = book.create_sheet(_("About")[:31])
    about.append([title])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
