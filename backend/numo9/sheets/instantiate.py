"""A working paper from a template for a period (L-03-T03).

``instantiate(version, organisation, period_start=…, period_end=…, book=…, name=…, user=…)``
creates a workbook with the version's tabs (cells, freeze panes, column widths), records where it
came from (``template_origin`` = the template's name, ``template_ref`` = the version's public id)
and fills the **parameters** — ``{{name}}`` placeholders in text cells, formulas and comments:

- ``{{period_start}}``, ``{{period_end}}`` — the period's first / last day, ISO (``2026-12-31``);
- ``{{prior_period_end}}`` — the day before the period starts (opening balances);
- ``{{book}}`` — ``accounting``, ``tax`` or ``both``;
- ``{{organisation}}`` — the organisation's name;
- ``{{account:<role>}}`` — the code of the account with that system role (``ar``, ``ap``,
  ``retained_earnings``…); ``bank`` = the first bank account by code; ``loan`` = the first live
  loan's loan account;
- ``{{range:<type>}}`` — ``"low:high"``, the lowest and highest codes of the live accounts of an
  account type (``revenue``, ``expense``…).

A text cell that is **only** a date placeholder (``{{period_end}}``) becomes that date (a serial,
``date`` format), so a heading shows "Dec 31, 2026". Template authors write placeholders inside
formula text literals: ``=GL("{{account:bank}}","{{period_start}}","{{period_end}}","{{book}}")``
resolves to the chosen period, so the ledger functions (L-02) evaluate for it at once. A
placeholder that can't be resolved (no AR account, unknown name) becomes empty text and is listed
in the result's ``unresolved``.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from .ledger import FUNCTION_BOOKS, _key
from .models import CellData, SheetsError, Workbook, Worksheet
from .template_models import TemplateVersion

PARAMETER = re.compile(r"\{\{\s*([a-z_]+(?::[a-z_]+)?)\s*\}\}")
#: Placeholder kinds other apps resolve: ``kind → callable(parameters, argument) → str | None``
#: (``{{t4:employment_income}}``, ``{{payroll_account:gross_wages}}`` — N-08-T24 year-end).
PARAMETER_PROVIDERS: dict[str, Any] = {}
DATE_PARAMETERS = ("period_start", "period_end", "prior_period_end")
EXCEL_EPOCH = dt.date(1899, 12, 30)


@dataclass
class Instantiated:
    workbook: Workbook
    unresolved: list[str] = field(default_factory=list)


class Parameters:
    """The values of one instantiation's placeholders (module docstring), resolved lazily."""

    def __init__(
        self, organisation: Any, period_start: dt.date, period_end: dt.date, book: str
    ) -> None:
        self.organisation = organisation
        self.values: dict[str, str] = {
            "period_start": period_start.isoformat(),
            "period_end": period_end.isoformat(),
            "prior_period_end": (period_start - dt.timedelta(days=1)).isoformat(),
            "book": book,
            "organisation": str(getattr(organisation, "name", "")),
        }
        self.dates = {
            "period_start": period_start,
            "period_end": period_end,
            "prior_period_end": period_start - dt.timedelta(days=1),
        }
        self.unresolved: set[str] = set()

    def _accounts(self) -> list[Any]:
        from numo9.ledger.models import Account

        return list(
            Account._base_manager.filter(organisation=self.organisation, deleted_at__isnull=True)
        )

    def resolve(self, name: str) -> str | None:
        if name in self.values:
            return self.values[name]
        kind, _sep, arg = name.partition(":")
        found: str | None = None
        if kind == "account" and arg:
            found = self._account(arg)
        elif kind == "range" and arg:
            codes = sorted((a.code for a in self._accounts() if a.type == arg), key=_key)
            found = f"{codes[0]}:{codes[-1]}" if codes else None
        elif kind in PARAMETER_PROVIDERS and arg:
            found = PARAMETER_PROVIDERS[kind](self, arg)
        if found is not None:
            self.values[name] = found
        return found

    def _account(self, role: str) -> str | None:
        accounts = self._accounts()
        if role == "bank":
            banks = sorted((a.code for a in accounts if a.is_bank), key=_key)
            return banks[0] if banks else None
        if role == "loan":
            from numo9.finance.models import Loan

            loan = (
                Loan._base_manager.filter(organisation=self.organisation, deleted_at__isnull=True)
                .select_related("loan_account")
                .order_by("pk")
                .first()
            )
            account = getattr(loan, "loan_account", None) if loan is not None else None
            return account.code if account is not None else None
        for account in accounts:
            if account.system_role == role:
                return str(account.code)
        return None

    def fill(self, text: str) -> str:
        def replace(match: re.Match[str]) -> str:
            name = match.group(1)
            value = self.resolve(name)
            if value is None:
                self.unresolved.add(name)
                return ""
            return value

        return PARAMETER.sub(replace, text)

    def cell(self, cell: Any) -> Any:
        """A template cell with its placeholders filled."""
        if isinstance(cell, str):
            whole = PARAMETER.fullmatch(cell.strip())
            if whole and whole.group(1) in DATE_PARAMETERS:
                return {"v": float((self.dates[whole.group(1)] - EXCEL_EPOCH).days), "z": "date"}
            return self.fill(cell) if "{{" in cell else cell
        if not isinstance(cell, dict):
            return cell
        filled = dict(cell)
        filled.pop("a", None)  # account references are bound per organisation (L-02-T03)
        if "f" in filled:
            filled.pop("v", None)
            filled["f"] = self.fill(str(filled["f"]))
        elif isinstance(filled.get("v"), str):
            whole = PARAMETER.fullmatch(str(filled["v"]).strip())
            if whole and whole.group(1) in DATE_PARAMETERS:
                filled["v"] = float((self.dates[whole.group(1)] - EXCEL_EPOCH).days)
                filled["z"] = "date"
            else:
                filled["v"] = self.fill(str(filled["v"]))
        if isinstance(filled.get("c"), dict) and isinstance(filled["c"].get("text"), str):
            filled["c"] = {**filled["c"], "text": self.fill(filled["c"]["text"])}
        return filled


def _free_name(organisation: Any, wanted: str) -> str:
    taken = {
        n.lower()
        for n in Workbook._base_manager.filter(
            organisation=organisation, deleted_at__isnull=True, name__istartswith=wanted[:150]
        ).values_list("name", flat=True)
    }
    if wanted.lower() not in taken:
        return wanted
    number = 2
    while f"{wanted} ({number})".lower() in taken:
        number += 1
    return f"{wanted} ({number})"


def instantiate(
    version: TemplateVersion,
    organisation: Any,
    *,
    period_start: dt.date,
    period_end: dt.date,
    book: str = "accounting",
    name: str = "",
    user: Any = None,
    tags: list[str] | None = None,
) -> Instantiated:
    """A new workbook from ``version`` for the period (module docstring)."""
    from .accounts import bind
    from .ledger import Chart
    from .tabs import refresh_values

    if not version.is_published:
        raise SheetsError.on(
            "template", _("Only a published template version can be used."), "sheets.template.draft"
        )
    if period_end < period_start:
        raise SheetsError.on(
            "period_end",
            _("The period can't end before it starts."),
            "sheets.workbook.period_order",
        )
    if book not in FUNCTION_BOOKS:
        raise SheetsError.on(
            "book", _("The book is accounting, tax or both."), "sheets.template.book"
        )
    template = version.template
    params = Parameters(organisation, period_start, period_end, book)
    tabs = version.content["tabs"]
    wanted = name.strip() or f"{template.name} — {period_end.isoformat()}"
    with transaction.atomic():
        workbook = Workbook.create(
            organisation,
            name=_free_name(organisation, wanted),
            created_by=user,
            period_start=period_start,
            period_end=period_end,
            tags=tags or [],
            first_tab=str(tabs[0]["name"]).strip(),
            template_origin=template.name,
            template_ref=version.public_id,
        )
        chart: Chart | None = None
        for index, tab in enumerate(tabs):
            sheet = (
                workbook.live_sheets().first()
                if index == 0
                else Worksheet.add(workbook, str(tab["name"]).strip(), created_by=user)
            )
            assert sheet is not None  # noqa: S101 — Workbook.create made the first tab
            sheet.frozen_rows = int(tab.get("frozen_rows", 0) or 0)
            sheet.frozen_cols = int(tab.get("frozen_cols", 0) or 0)
            sheet.col_widths = dict(tab.get("col_widths") or {})
            sheet.save()
            cells = {}
            for where, cell in (tab.get("cells") or {}).items():
                filled = params.cell(cell)
                if isinstance(filled, dict) and "f" in filled:
                    chart = chart or Chart(organisation)
                    filled = bind(filled, None, chart)
                cells[where] = filled
            data = CellData.objects.get(worksheet=sheet)
            data.cells = cells
            data.updated_by = user
            data.save()
        refresh_values(workbook)  # the ledger values of the chosen period, at once
    return Instantiated(workbook, sorted(params.unresolved))
