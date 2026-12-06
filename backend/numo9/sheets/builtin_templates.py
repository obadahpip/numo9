"""Built-in working-paper templates (L-03-T07).

Seven templates every organisation gets — lead schedule, bank / AR / AP reconciliations, CCA
continuity, loan continuity and book reconciliation — written with the ledger functions (L-02) and
the instantiation placeholders (``numo9.sheets.instantiate``), so a new sheet shows the chosen
period's figures at once and ties to the matching report:

- **Lead schedule** — ``TB`` of each account type's code range (``{{range:asset}}`` …) at the
  period end and the prior period end, the movement with ``GL``, checks; ties to the trial
  balance of the book (Σ per type; total 0);
- **Bank reconciliation** — ``GLBAL`` of the bank account (``{{account:bank}}``); statement
  balance, deposits in transit and outstanding cheques are entered; ties to the bank account's
  trial-balance row;
- **AR / AP reconciliation** — ``GLBAL`` of the AR / AP control account (AP shown as a positive
  payable) vs the aged report's total (entered); ties to the control account's row;
- **CCA continuity** — ``ASSETNBV`` closing UCC of every class and of common classes (tax book)
  and the register NBV (accounting); ties to the CCA schedule and the fixed-asset continuity;
- **Loan continuity** — opening, movement and closing of the loan account
  (``{{account:loan}}``); ties to the loan account's row;
- **Book reconciliation** — net income from ``GL`` of the revenue and expense ranges in each
  book and the difference; ties to the Book reconciliation summary.

``ensure_builtin_templates()`` creates the templates on first use and publishes a new version when
the content below changes (published versions never change); it's called by the gallery API.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction

from .template_models import SheetTemplate, TemplateCategory, TemplateScope
from .templates import new_version, publish

END = '"{{period_end}}"'
PRIOR = '"{{prior_period_end}}"'
START = '"{{period_start}}"'
BOOK = '"{{book}}"'
MONEY = "currency"


def _f(formula: str, z: str = MONEY) -> dict[str, Any]:
    return {"f": formula, "z": z}


def _heading(title: str) -> dict[str, Any]:
    return {
        "A1": title,
        "A2": "{{organisation}}",
        "A3": "Period",
        "B3": "{{period_start}}",
        "C3": "{{period_end}}",
        "D3": "Book: {{book}}",
    }


def _lead_schedule() -> dict[str, Any]:
    cells = _heading("Lead schedule")
    cells.update({"A5": "Group", "B5": "Codes", "C5": "Prior balance", "D5": "Movement"})
    cells.update({"E5": "Balance", "F5": "Check"})
    groups = [
        ("Assets", "asset"),
        ("Liabilities", "liability"),
        ("Equity", "equity"),
        ("Revenue", "revenue"),
        ("Expenses", "expense"),
    ]
    for i, (label, kind) in enumerate(groups, start=6):
        cells[f"A{i}"] = label
        cells[f"B{i}"] = f"{{{{range:{kind}}}}}"
        cells[f"C{i}"] = _f(f"=TB(B{i},{PRIOR},{BOOK})")
        cells[f"D{i}"] = _f(f"=GL(B{i},{START},{END},{BOOK})")
        cells[f"E{i}"] = _f(f"=TB(B{i},{END},{BOOK})")
        cells[f"F{i}"] = _f(f"=ROUND(C{i}+D{i}-E{i},2)")
    cells["A12"] = "Total (0 when the ranges cover the chart)"
    for col in "CDE":
        cells[f"{col}12"] = _f(f"=ROUND(SUM({col}6:{col}10),2)")
    cells["A13"] = "Trial balance total"
    cells["E13"] = _f(f'=TB("*",{END},{BOOK})')
    return {
        "tabs": [
            {"name": "Lead schedule", "frozen_rows": 5, "col_widths": {"A": 260}, "cells": cells}
        ]
    }


def _reconciliation(title: str, role: str, sign: str, other: str, label: str) -> dict[str, Any]:
    cells = _heading(title)
    cells.update(
        {
            "A5": "Account",
            "B5": f"{{{{account:{role}}}}}",
            "A6": "Balance per general ledger",
            "B6": _f(f"={sign}GLBAL(B5,{END},{BOOK})"),
            "A7": other,
            "B7": {"v": 0, "z": MONEY},
            "A8": "Difference",
            "B8": _f("=ROUND(B7-B6,2)"),
            "A10": label,
        }
    )
    return {"tabs": [{"name": title[:31], "col_widths": {"A": 300}, "cells": cells}]}


def _bank_rec() -> dict[str, Any]:
    cells = _heading("Bank reconciliation")
    cells.update(
        {
            "A5": "Bank account",
            "B5": "{{account:bank}}",
            "A6": "Balance per general ledger",
            "B6": _f(f"=GLBAL(B5,{END},{BOOK})"),
            "A7": "Balance per bank statement",
            "B7": {"v": 0, "z": MONEY},
            "A8": "Deposits in transit",
            "B8": {"v": 0, "z": MONEY},
            "A9": "Outstanding cheques",
            "B9": {"v": 0, "z": MONEY},
            "A10": "Adjusted bank balance",
            "B10": _f("=B7+B8-B9"),
            "A11": "Difference (adjusted bank − ledger)",
            "B11": _f("=ROUND(B10-B6,2)"),
        }
    )
    return {"tabs": [{"name": "Bank reconciliation", "col_widths": {"A": 300}, "cells": cells}]}


def _cca_continuity() -> dict[str, Any]:
    cells = _heading("CCA continuity")
    cells.update(
        {
            "A5": "Class",
            "B5": "Closing UCC (tax book)",
            "A6": "All classes",
            "B6": _f(f'=IFERROR(ASSETNBV("*",{END},"tax"),0)'),
        }
    )
    for i, class_no in enumerate(("1", "8", "10", "10.1", "12", "50"), start=7):
        cells[f"A{i}"] = f"Class {class_no}"
        cells[f"B{i}"] = _f(f'=IFERROR(ASSETNBV("{class_no}",{END},"tax"),0)')
    cells["A14"] = "Net book value per the asset register (accounting book)"
    cells["B14"] = _f(f'=ASSETNBV("*",{END},"accounting")')
    cells["A15"] = "Book-tax difference (NBV − UCC)"
    cells["B15"] = _f("=ROUND(B14-B6,2)")
    return {"tabs": [{"name": "CCA continuity", "col_widths": {"A": 340}, "cells": cells}]}


def _loan_continuity() -> dict[str, Any]:
    cells = _heading("Loan continuity")
    cells.update(
        {
            "A5": "Loan account",
            "B5": "{{account:loan}}",
            "A6": "Opening balance",
            "B6": _f(f"=-GLBAL(B5,{PRIOR},{BOOK})"),
            "A7": "Advances less repayments",
            "B7": _f(f"=-GL(B5,{START},{END},{BOOK})"),
            "A8": "Closing balance",
            "B8": _f(f"=-GLBAL(B5,{END},{BOOK})"),
            "A9": "Check (opening + movement − closing)",
            "B9": _f("=ROUND(B6+B7-B8,2)"),
            "A10": "Balance per lender statement",
            "B10": {"v": 0, "z": MONEY},
            "A11": "Difference",
            "B11": _f("=ROUND(B10-B8,2)"),
        }
    )
    return {"tabs": [{"name": "Loan continuity", "col_widths": {"A": 300}, "cells": cells}]}


def _book_reconciliation() -> dict[str, Any]:
    cells = _heading("Book reconciliation")
    cells["D3"] = "Accounting and tax books"
    cells.update(
        {
            "A5": "Revenue codes",
            "B5": "{{range:revenue}}",
            "A6": "Expense codes",
            "B6": "{{range:expense}}",
            "A8": "Net income — accounting book",
            "B8": _f(f'=-(GL(B5,{START},{END},"accounting")+GL(B6,{START},{END},"accounting"))'),
            "A9": "Book-tax adjustments",
            "B9": _f("=ROUND(B10-B8,2)"),
            "A10": "Net income for tax — tax book",
            "B10": _f(f'=-(GL(B5,{START},{END},"tax")+GL(B6,{START},{END},"tax"))'),
            "A12": "Amortization (accounting) vs CCA (tax): see the Book reconciliation report",
        }
    )
    return {"tabs": [{"name": "Book reconciliation", "col_widths": {"A": 320}, "cells": cells}]}


BUILTINS: tuple[dict[str, Any], ...] = (
    {
        "key": "lead-schedule",
        "name": "Lead schedule",
        "category": TemplateCategory.LEAD_SCHEDULE,
        "description": "Trial balance by account group: prior balance, movement, balance, checks.",
        "content": _lead_schedule,
    },
    {
        "key": "bank-reconciliation",
        "name": "Bank reconciliation",
        "category": TemplateCategory.BANK_REC,
        "description": "Ledger balance vs bank statement with deposits in transit and cheques.",
        "content": _bank_rec,
    },
    {
        "key": "ar-reconciliation",
        "name": "AR reconciliation",
        "category": TemplateCategory.AR_REC,
        "description": "AR control account vs the Aged Receivables report.",
        "content": lambda: _reconciliation(
            "AR reconciliation",
            "ar",
            "",
            "Total per Aged Receivables report",
            "Enter the Aged Receivables total for the period end.",
        ),
    },
    {
        "key": "ap-reconciliation",
        "name": "AP reconciliation",
        "category": TemplateCategory.AP_REC,
        "description": "AP control account vs the Aged Payables report.",
        "content": lambda: _reconciliation(
            "AP reconciliation",
            "ap",
            "-",
            "Total per Aged Payables report",
            "Enter the Aged Payables total for the period end (payables as positive amounts).",
        ),
    },
    {
        "key": "cca-continuity",
        "name": "CCA continuity",
        "category": TemplateCategory.CCA_CONTINUITY,
        "description": "Closing UCC by class (tax book) next to the register's net book value.",
        "content": _cca_continuity,
    },
    {
        "key": "loan-continuity",
        "name": "Loan continuity",
        "category": TemplateCategory.LOAN_CONTINUITY,
        "description": "Opening, advances less repayments and closing of a loan, vs the lender.",
        "content": _loan_continuity,
    },
    {
        "key": "book-reconciliation",
        "name": "Book reconciliation",
        "category": TemplateCategory.BOOK_RECONCILIATION,
        "description": "Accounting net income to net income for tax (two books).",
        "content": _book_reconciliation,
    },
)


#: Built-in templates other apps contribute (same keys as ``BUILTINS``): e.g. the year-end "T4
#: Summary vs GL reconciliation" (N-08-T24) registers itself from ``YearendConfig.ready``.
EXTRA_BUILTINS: list[dict[str, Any]] = []


def register_builtin(spec: dict[str, Any]) -> None:
    """Add a built-in template spec (idempotent per key)."""
    EXTRA_BUILTINS[:] = [s for s in EXTRA_BUILTINS if s["key"] != spec["key"]] + [spec]


def all_builtins() -> tuple[dict[str, Any], ...]:
    return (*BUILTINS, *EXTRA_BUILTINS)


def ensure_builtin_templates() -> list[SheetTemplate]:
    """Create missing built-in templates; publish a new version where the content changed."""
    found = []
    with transaction.atomic():
        for spec in all_builtins():
            content = spec["content"]()
            template = SheetTemplate.objects.filter(
                scope=TemplateScope.BUILTIN, key=spec["key"]
            ).first()
            if template is None:
                template = SheetTemplate(
                    scope=TemplateScope.BUILTIN,
                    key=spec["key"],
                    name=spec["name"],
                    category=spec["category"],
                    description=spec["description"],
                )
                template.save()
            current = template.current
            if current is None or current.content != content:
                publish(new_version(template, content, notes="Numo9 built-in template"))
            found.append(template)
    return found
