"""The printable stock-take count sheet (H-07-T16): a Letter PDF (WeasyPrint, the A-10-T16 document
baseline: 1 in margins, brand header, page numbers) for counting on paper.

``sheet_context(take, language)`` → the template context: title "Stock take ST-0004" (or "Draft
stock take"), the organisation's display name, the location (code, name), the status and start
time, and one row per line in the screen's order — number, item (code and name), batch or serial,
base unit, the **system quantity only when the count isn't blind or is already submitted** (blind
counters never see it, on paper either), and the counted quantity when there is one (else an empty
box to write in). ``render_sheet(take, language)`` → the PDF bytes; ``sheet_filename(take)``.
"""

from __future__ import annotations

from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_date
from numo9.tenancy.context import org_context

from .models import StockTake, StockTakeStatus
from .stock import format_qty


def _qty(value: Any) -> str:
    return format_qty(value) if value is not None else ""


def sheet_context(take: StockTake, language: str = "en-ca") -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings

    from .stocktake_api import show_system

    organisation = take.organisation
    with org_context(organisation), translation.override(language):
        settings = get_settings(organisation)
        system = show_system(take)
        status = str(StockTakeStatus(take.status).label)
        started = (
            format_date(take.started_at.date(), language) if take.started_at is not None else ""
        )
        rows = []
        for number, line in enumerate(
            take.lines.select_related("item", "item__base_unit", "batch", "serial").order_by(
                "position", "pk"
            ),
            start=1,
        ):
            item = line.item
            unit = item.base_unit.code if item.base_unit is not None else ""
            tracking = (
                _("Batch %(number)s") % {"number": line.batch.number}
                if line.batch is not None
                else _("Serial %(number)s") % {"number": line.serial.number}
                if line.serial is not None
                else ""
            )
            rows.append(
                {
                    "number": number,
                    "item": f"{item.code} · {item.name}",
                    "tracking": tracking,
                    "unit": unit,
                    "system": _qty(line.snapshot_qty) if system else "",
                    "counted": _qty(line.counted_qty),
                }
            )
        return {
            "title": _("Stock take %(number)s") % {"number": take.number}
            if take.number
            else _("Draft stock take"),
            "organisation": settings.display_name or organisation.name,
            "location_line": _("Location: %(code)s · %(name)s")
            % {"code": take.location.code, "name": take.location.name},
            "status_line": _("%(status)s · started %(date)s") % {"status": status, "date": started}
            if started
            else status,
            "blind": take.blind and not system,
            "show_system": system,
            "rows": rows,
            "issuer": {"legal_name": settings.legal_name or settings.display_name or ""},
        }


def render_sheet(take: StockTake, language: str = "en-ca") -> bytes:
    from numo9.documents.pdf import render_pdf

    return render_pdf(
        "inventory/stock_take_sheet.html", sheet_context(take, language), locale=language
    )


def sheet_filename(take: StockTake) -> str:
    return f"stock-take-{take.number or 'draft'}.pdf"
