"""The pack PDF (K-06-T06, T07): one WeasyPrint document from a run's stored content.

``render_pack_pdf(content, options, *, draft, language)`` — the cover (title, subtitle, legal and
display names, period, book, "Prepared by" the practice when branding is on), the contents (each
section's title with its page number), then the sections in order: report tables (the K-01 report
body's rows and totals, amounts formatted like the exports), key figures, letters (engagement
reports) and commentary. Letter, 1 in margins (``documents/base.html``). A draft carries
"Draft — not for distribution" across every page (the documents watermark hook); a published pack
is rendered from the same content without it.

Nothing here reads the ledger: everything comes from ``content`` (the run's snapshot).
"""

from __future__ import annotations

import io
from decimal import Decimal, InvalidOperation
from typing import Any

from django.utils import translation
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_money
from numo9.documents.pdf import register_watermark, render_pdf

#: Context key the pack watermark hook reads.
WATERMARK_KEY = "pack_watermark"


@register_watermark
def _pack_watermark(context: dict[str, Any]) -> str:
    return str(context.get(WATERMARK_KEY) or "")


def draft_watermark(language: str) -> str:
    with translation.override(language):
        return str(_("Draft — not for distribution"))


def _money(value: Any, language: str) -> str:
    if value in (None, ""):
        return ""
    return format_money(value, language)


def _metric(metric: dict[str, Any], language: str) -> str:
    value = metric.get("value")
    if value in (None, ""):
        return "—"
    if metric.get("format") == "money":
        return format_money(value, language)
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return str(value)
    if metric.get("format") == "percent":
        return f"{number:.1f} %"
    shown = f"{number:,.2f}"
    return shown.replace(",", " ").replace(".", ",") if language.startswith("fr") else shown


def _section(item: dict[str, Any], language: str) -> dict[str, Any]:
    body = item.get("body") or {}
    out = {"title": item.get("title") or "", "kind": item.get("kind")}
    if item.get("kind") == "report":
        rows = list(body.get("rows") or []) + list(body.get("totals") or [])
        out.update(
            header=body.get("header") or {},
            columns=body.get("columns") or [],
            table=[
                {
                    "label": row.get("label", ""),
                    "kind": row.get("kind", "row"),
                    "indent": int(row.get("level") or 0) * 12,
                    "cells": [_money(v, language) for v in row.get("values") or []],
                }
                for row in rows
            ],
        )
    elif item.get("kind") == "metrics":
        out["metrics"] = [
            {"label": m.get("label", ""), "shown": _metric(m, language)}
            for m in body.get("metrics") or []
        ]
    elif item.get("kind") == "letter":
        out["blocks"] = body.get("blocks") or []
    else:
        out["paragraphs"] = body.get("paragraphs") or []
    return out


def render_pack_pdf(
    content: dict[str, Any], options: dict[str, Any], *, draft: bool, language: str = "en-ca"
) -> bytes:
    cover = content.get("cover") or {}
    context = {
        "issuer": {"legal_name": cover.get("legal_name", "")},
        "cover": cover,
        "options": options,
        "sections": [_section(item, language) for item in content.get("sections") or []],
        WATERMARK_KEY: draft_watermark(language) if draft else "",
    }
    return render_pdf("packs/pack.html", context, locale=language)


def page_count(pdf: bytes) -> int:
    import pypdf

    return len(pypdf.PdfReader(io.BytesIO(pdf)).pages)
