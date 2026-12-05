"""Sheet versions (L-03-T04): snapshots and restore as a copy.

- ``snapshot(workbook, reason, note, user)`` — a new ``SheetVersion`` (number + 1) holding every
  live tab as stored now: name, position, freeze panes, column widths and cells (formulas with
  the values they showed). Taken by a manual save point (reason required) and by every sign-off;
- ``restore_copy(version, user)`` — a **new** workbook "<name> (v3)" (unique) with the snapshot's
  tabs, the same period, tags and template origin; its values are recalculated. The workbook the
  version belongs to is never overwritten.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.db.models import Max
from django.utils.translation import gettext_lazy as _

from .models import CellData, SheetsError, SheetVersion, VersionReason, Workbook, Worksheet

NOTE_MAX = 200


def snapshot_of(workbook: Workbook) -> dict[str, Any]:
    sheets = list(workbook.live_sheets())
    data = {d.worksheet_id: d.cells for d in CellData.objects.filter(worksheet__in=sheets)}
    return {
        "tabs": [
            {
                "name": s.name,
                "position": s.position,
                "frozen_rows": s.frozen_rows,
                "frozen_cols": s.frozen_cols,
                "col_widths": s.col_widths,
                "cells": data.get(s.pk, {}),
            }
            for s in sheets
        ]
    }


def snapshot(workbook: Workbook, reason: str, note: str = "", user: Any = None) -> SheetVersion:
    """Store a version of ``workbook`` now (module docstring)."""
    note = (note or "").strip()
    if reason == VersionReason.SAVE_POINT and not note:
        raise SheetsError.on(
            "note", _("Say why you're saving this version."), "sheets.version.note_required"
        )
    if len(note) > NOTE_MAX:
        raise SheetsError.on(
            "note",
            _("A reason has at most %(max)s characters."),
            "sheets.version.note_too_long",
            max=NOTE_MAX,
        )
    with transaction.atomic():
        Workbook._base_manager.select_for_update().filter(pk=workbook.pk).first()
        last = (
            SheetVersion._base_manager.filter(workbook=workbook).aggregate(n=Max("number"))["n"]
            or 0
        )
        version = SheetVersion(
            organisation_id=workbook.organisation_id,
            workbook=workbook,
            number=last + 1,
            reason=reason,
            note=note,
            snapshot=snapshot_of(workbook),
            created_by=user,
        )
        version.save()
    return version


def restore_copy(version: SheetVersion, user: Any = None) -> Workbook:
    """A new workbook from ``version`` (module docstring)."""
    from .instantiate import _free_name
    from .tabs import refresh_values

    source = version.workbook
    tabs = version.snapshot.get("tabs") or []
    if not tabs:
        raise SheetsError.on("version", _("This version has no tabs."), "sheets.version.empty")
    with transaction.atomic():
        copy = Workbook.create(
            source.organisation,
            name=_free_name(source.organisation, f"{source.name[:180]} (v{version.number})"),
            created_by=user,
            period_start=source.period_start,
            period_end=source.period_end,
            tags=list(source.tags),
            first_tab=str(tabs[0]["name"]),
            template_origin=source.template_origin,
            template_ref=source.template_ref,
        )
        for index, tab in enumerate(sorted(tabs, key=lambda t: t.get("position", 0))):
            sheet = (
                copy.live_sheets().first()
                if index == 0
                else Worksheet.add(copy, str(tab["name"]), created_by=user)
            )
            assert sheet is not None  # noqa: S101 — Workbook.create made the first tab
            sheet.frozen_rows = int(tab.get("frozen_rows") or 0)
            sheet.frozen_cols = int(tab.get("frozen_cols") or 0)
            sheet.col_widths = dict(tab.get("col_widths") or {})
            sheet.save()
            CellData.objects.filter(worksheet=sheet).update(cells=dict(tab.get("cells") or {}))
        refresh_values(copy)
    return copy
