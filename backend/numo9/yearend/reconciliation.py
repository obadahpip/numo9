"""Sheets template "T4 Summary vs GL reconciliation" (N-08-T24, on the L-03 working papers).

A built-in template (``numo9.sheets.builtin_templates.register_builtin``, category *Other*) that,
instantiated for the tax year (period 1 January – 31 December), puts the **T4 Summary** next to the
**ledger** with the L-02 ledger functions, so the working paper recalculates with the books:

- **Employment income** — T4 Summary box 14 vs the movement of the gross wages expense account
  (``GL`` of the payroll GL mapping's account, N-02-T09) less the employer contributions when they
  post to the same account; the difference names the usual causes
  (taxable benefits reported but not expensed as wages, wages paid outside payroll, timing);
- **Source deductions** — employee CPP (16) + CPP2 (16A), EI (18), income tax (22) and the
  employer CPP / CPP2 / EI of the Summary (= the deductions reported), the **credit movement** of
  the CPP, EI and income-tax payable accounts over the year, and the remittances paid in the year
  (from the remittance schedule, N-07, when it is wired — else 0, an input cell); the check
  *deductions reported − remittances − liability movement* is 0 when the books tie (opening
  balances drop out because both sides are movements of the year).

Placeholders it adds to the instantiation (``numo9.sheets.instantiate.PARAMETER_PROVIDERS``; names
are letters and underscores only, so the T4 figures use the kind ``yearend``):

- ``{{yearend:<figure>}}`` — a T4 Summary figure of the tax year ``period_end.year``:
  ``employment_income`` (14), ``cpp`` (16), ``cpp_second`` (16A), ``ei`` (18), ``income_tax``
  (22), ``employer_cpp``, ``employer_cpp_second``, ``employer_ei`` (the stored Summary's employer
  contributions, N-08-T08), ``slips``, ``remittances`` — always a number ("0.00" when absent);
- ``{{payroll_account:<purpose>}}`` — the code of the account a payroll purpose posts to
  (``numo9.payroll.glmap.find_account``);
- ``{{payroll_liability:<purpose>}}`` — the same for CPP / EI / income-tax payable, but an account
  already counted by an earlier purpose (CPP → EI → income tax) gives an empty range, so a shared
  liability account is counted once.

Québec: QPP, QPIP and Québec tax are reported on the RL-1 and remitted to Revenu Québec — they are
not on the T4 Summary and not in this reconciliation.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context

from . import boxes as box_catalogue

TEMPLATE_KEY = "t4-summary-gl-reconciliation"
EMPTY_RANGE = "~:~"  # a range no account code falls in (GL / TB give 0)
LIABILITY_ORDER: tuple[str, ...] = ("cpp_payable", "ei_payable", "income_tax_payable")
FIGURES: dict[str, tuple[str, ...]] = {
    "employment_income": ("14",),
    "cpp": ("16",),
    "cpp_second": ("16A",),
    "ei": ("18",),
    "income_tax": ("22",),
    "employer_cpp": ("employer_cpp",),
    "employer_cpp_second": ("employer_cpp2",),
    "employer_ei": ("employer_ei",),
}

END = '"{{period_end}}"'
START = '"{{period_start}}"'
BOOK = '"{{book}}"'


def _f(formula: str) -> dict[str, Any]:
    return {"f": formula, "z": "currency"}


def content() -> dict[str, Any]:
    cells: dict[str, Any] = {
        "A1": "T4 Summary vs GL reconciliation",
        "A2": "{{organisation}}",
        "A3": "Period",
        "B3": "{{period_start}}",
        "C3": "{{period_end}}",
        "D3": "Book: {{book}}",
        "A5": "Employment income",
        "A6": "T4 Summary box 14 — employment income",
        "B6": _f("={{yearend:employment_income}}"),
        "A7": "Gross wages expense — account {{payroll_account:gross_wages}} (GL)",
        "B7": _f(f'=GL("{{{{payroll_account:gross_wages}}}}",{START},{END},{BOOK})'),
        "A8": "Less employer contributions posted to the same account",
        "B8": _f("={{yearend:employer_in_wages}}"),
        "A9": "Difference (taxable benefits, wages paid outside payroll, timing)",
        "B9": _f("=ROUND(B6-(B7-B8),2)"),
        "A11": "Source deductions",
        "A12": "Employee CPP (box 16) and second CPP (box 16A)",
        "B12": _f("={{yearend:cpp}}+{{yearend:cpp_second}}"),
        "A13": "Employee EI premiums (box 18)",
        "B13": _f("={{yearend:ei}}"),
        "A14": "Income tax deducted (box 22)",
        "B14": _f("={{yearend:income_tax}}"),
        "A15": "Employer CPP and second CPP (T4 Summary)",
        "B15": _f("={{yearend:employer_cpp}}+{{yearend:employer_cpp_second}}"),
        "A16": "Employer EI premiums (T4 Summary)",
        "B16": _f("={{yearend:employer_ei}}"),
        "A17": "Deductions reported on the T4 Summary",
        "B17": _f("=ROUND(SUM(B12:B16),2)"),
        "A19": "CPP payable — movement of the year (GL credit)",
        "B19": _f(f'=-GL("{{{{payroll_liability:cpp_payable}}}}",{START},{END},{BOOK})'),
        "A20": "EI payable — movement of the year (GL credit)",
        "B20": _f(f'=-GL("{{{{payroll_liability:ei_payable}}}}",{START},{END},{BOOK})'),
        "A21": "Income tax payable — movement of the year (GL credit)",
        "B21": _f(f'=-GL("{{{{payroll_liability:income_tax_payable}}}}",{START},{END},{BOOK})'),
        "A22": "Remittances paid in the year (remittance schedule; enter them if blank)",
        "B22": _f("={{yearend:remittances}}"),
        "A23": "Check: deductions reported − remittances − liability movement (0 when it ties)",
        "B23": _f("=ROUND(B17-B22-SUM(B19:B21),2)"),
        "A25": (
            "QPP, QPIP and Québec income tax are reported on the RL-1 and remitted to Revenu "
            "Québec: they are not part of this reconciliation."
        ),
    }
    return {"tabs": [{"name": "T4 vs GL", "col_widths": {"A": 420, "B": 140}, "cells": cells}]}


def template_spec() -> dict[str, Any]:
    from numo9.sheets.template_models import TemplateCategory

    return {
        "key": TEMPLATE_KEY,
        "name": "T4 Summary vs GL reconciliation",
        "category": TemplateCategory.OTHER,
        "description": (
            "T4 Summary employment income and source deductions next to the wages expense, the "
            "payroll liability movement and the remittances of the year."
        ),
        "content": content,
    }


def _summary_figures(organisation: Any, tax_year: int) -> dict[str, Decimal]:
    from .hub import slip_year_for
    from .models import SlipType
    from .summaries import compute_summary, slips_of
    from .xmlwriter import summary_totals

    slip_year = slip_year_for(organisation, tax_year)
    if slip_year is None:
        return {}
    with org_context(organisation):
        _count, totals = summary_totals(slip_year, SlipType.T4)
        figures = dict(totals)
        figures["slips"] = Decimal(len(slips_of(slip_year, SlipType.T4)))
        remittances = compute_summary(slip_year, SlipType.T4).remittances
        if remittances is not None:
            figures["remittances"] = remittances
        return figures


def t4_figure(params: Any, name: str) -> str | None:
    """``{{yearend:<name>}}`` (module docstring)."""
    if name not in FIGURES and name not in ("slips", "remittances", "employer_in_wages"):
        return None
    tax_year = params.dates["period_end"].year
    figures = _summary_figures(params.organisation, tax_year)
    if name == "employer_in_wages":
        # unmapped employer contributions post to the wages account (numo9.payroll.glmap)
        same = _code(params.organisation, "employer_contributions") == _code(
            params.organisation, "gross_wages"
        )
        employer = sum(
            (
                figures.get(c, Decimal("0"))
                for c in ("employer_cpp", "employer_cpp2", "employer_ei")
            ),
            Decimal("0"),
        )
        return box_catalogue.as_text(employer if same else Decimal("0"))
    if name == "slips":
        return str(int(figures.get("slips", 0)))
    if name == "remittances":
        return box_catalogue.as_text(figures.get("remittances", Decimal("0")))
    total = sum((figures.get(code, Decimal("0")) for code in FIGURES[name]), Decimal("0"))
    return box_catalogue.as_text(total)


def _code(organisation: Any, purpose: str) -> str | None:
    from numo9.payroll.glmap import find_account
    from numo9.payroll.models import GLPurpose

    if purpose not in GLPurpose.values:
        return None
    with org_context(organisation):
        account = find_account(organisation, purpose)
    return str(account.code) if account is not None else None


def payroll_account(params: Any, purpose: str) -> str | None:
    """``{{payroll_account:<purpose>}}`` — the account code of a payroll purpose."""
    return _code(params.organisation, purpose)


def payroll_liability(params: Any, purpose: str) -> str | None:
    """``{{payroll_liability:<purpose>}}`` — like ``payroll_account`` but each account once."""
    if purpose not in LIABILITY_ORDER:
        return None
    code = _code(params.organisation, purpose)
    if code is None:
        return EMPTY_RANGE
    earlier = {
        _code(params.organisation, p) for p in LIABILITY_ORDER[: LIABILITY_ORDER.index(purpose)]
    }
    return EMPTY_RANGE if code in earlier else code


def register() -> None:
    from numo9.sheets.builtin_templates import register_builtin
    from numo9.sheets.instantiate import PARAMETER_PROVIDERS

    register_builtin(template_spec())
    PARAMETER_PROVIDERS["yearend"] = t4_figure
    PARAMETER_PROVIDERS["payroll_account"] = payroll_account
    PARAMETER_PROVIDERS["payroll_liability"] = payroll_liability
