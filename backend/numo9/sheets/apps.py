from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The record types of the sheets' audit history (L-01).
SHEETS_AUDIT_TYPES = ("sheets.Workbook", "sheets.Worksheet")


class SheetsConfig(AppConfig):
    """Sheets — working papers (L-01): workbooks of worksheets whose cells are one sparse JSON
    object per sheet, a formula engine shared with the browser (ADR-0013) and autosave by cell
    patches. L-02 adds ledger functions, L-03 templates / versions / period lock, L-04 XLSX."""

    name = "numo9.sheets"
    label = "sheets"
    verbose_name = _("Sheets")

    def ready(self) -> None:
        from numo9.adjustments.working_paper import register_target
        from numo9.audit.query import register_scope
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import ledger_functions  # noqa: F401 — registers GL, GLBAL, TB, GLTAX, ASSETNBV
        from .working_paper import SheetTemplatesTarget

        # K-10's "Send to working paper" makes the working paper from an L-03 template.
        register_target(SheetTemplatesTarget())

        # The sheets' history in the audit viewer: ``?scope=sheets``.
        register_scope("sheets", SHEETS_AUDIT_TYPES)
        SWEEP_FACTORIES["sheets.Workbook"] = _sweep_workbook
        SWEEP_FACTORIES["sheets.Worksheet"] = _sweep_worksheet


def _sweep_workbook(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import Workbook

    with org_context(organisation):
        return Workbook.create(organisation, name=f"Sweep {uuid.uuid4().hex[:8]}")


def _sweep_worksheet(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    with org_context(organisation):
        return _sweep_workbook(organisation).sheets.get()
