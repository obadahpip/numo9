"""The L-03 working-paper target of K-10's "Send to working paper" (K-10-T08 hook).

K-10 (adjusted trial balance) defines the interface in ``numo9.adjustments.working_paper``; the
sheets register this target in ``SheetsConfig.ready``:

- ``templates(organisation)`` — the published templates the organisation may use
  (``numo9.sheets.templates.available_templates``, built-ins ensured first): built-in, practice
  and organisation ones, keyed by the template's public id, the built-in lead schedule first (the
  default lead sheet);
- ``send(request)`` — instantiates the chosen template (``None`` = the built-in lead schedule) for
  the run's period and book through ``numo9.sheets.instantiate.instantiate``. The working paper's
  ledger cells (GL / GLBAL / TB) read the same posted ledger as the run, so its figures tie to the
  adjusted trial balance's opening / movement / closing columns; draft adjustments stay on the
  K-10 screen (they are not in the ledger until posted).

Permissions are checked by K-10's endpoint (``accounting.sheets.manage`` as well as the report).
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.adjustments.working_paper import (
    TemplateOption,
    WorkingPaperRequest,
    WorkingPaperResult,
)

#: The built-in template used when the request names none.
DEFAULT_TEMPLATE_KEY = "lead-schedule"


class SheetTemplatesTarget:
    """Working papers from the L-03 sheet templates."""

    def _available(self, organisation: Any) -> list[tuple[Any, Any]]:
        from .builtin_templates import ensure_builtin_templates
        from .templates import available_templates

        ensure_builtin_templates()  # as the template gallery does (L-03-T07)
        found = available_templates(organisation)
        found.sort(key=lambda pair: pair[0].key != DEFAULT_TEMPLATE_KEY)
        return found

    def templates(self, organisation: Any) -> list[TemplateOption]:
        return [
            TemplateOption(key=str(template.public_id), name=template.name)
            for template, _version in self._available(organisation)
        ]

    def send(self, request: WorkingPaperRequest) -> WorkingPaperResult:
        from .instantiate import instantiate
        from .models import SheetsError

        found = self._available(request.organisation)
        if request.template:
            chosen = [pair for pair in found if str(pair[0].public_id) == request.template]
        else:
            chosen = [pair for pair in found if pair[0].key == DEFAULT_TEMPLATE_KEY]
        if not chosen:
            raise SheetsError.on(
                "template",
                _("This template doesn't exist or has no published version."),
                "sheets.template.not_found",
            )
        template, version = chosen[0]
        name = _("%(template)s — %(start)s to %(end)s (%(book)s)") % {
            "template": template.name,
            "start": request.date_from.isoformat(),
            "end": request.date_to.isoformat(),
            "book": request.book,
        }
        made = instantiate(
            version,
            request.organisation,
            period_start=request.date_from,
            period_end=request.date_to,
            book=request.book,
            name=name,
            user=request.user,
        )
        workbook = made.workbook
        return WorkingPaperResult(
            id=str(workbook.public_id),
            name=workbook.name,
            url=f"/o/{request.organisation.public_id}/accounting/sheets/{workbook.public_id}",
        )
