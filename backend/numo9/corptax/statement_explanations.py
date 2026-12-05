"""Plain-language explanations of the tax statements' adjustments (K-08-T09).

The side-by-side statements open a line with an adjustment to one row per reason, each with a
sentence a business owner understands ("Amortization added back — tax uses CCA instead"). The
sentences are keyed:

- by **Schedule 1 category** (K-07-T04 seed: ``amortization``, ``cca``, ``meals_entertainment``…)
  for income-statement lines, plus ``accounting_only`` / ``tax_only`` for one-book lines without a
  category; a category added later without its own sentence falls back to its K-07 description;
- by **balance-sheet reason** (``capital_assets_at_ucc``, ``income_tax_payable``,
  ``income_tax_current_year``, ``income_tax_earlier_years``, ``one_book_entries``);
- for the **computed lines** (``net_income_for_tax``, ``income_tax``, ``net_income_after_tax``).

``explain(key)`` → ``(label, sentence)`` in the active language; ``annotate(explanations)`` adds
``label`` (kept when a builder already set one) and ``text`` to every entry of a statement's
``explanations`` (row key → entries). The strings are listed for review in
``docs/specs/tax-statements.md``.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

#: key → (label, plain-language sentence).
EXPLANATIONS: dict[str, tuple[Any, Any]] = {
    # Schedule 1 categories (income statement)
    "amortization": (
        _("Amortization added back"),
        _(
            "Amortization in the books isn't deductible for tax — it is added back, and tax uses "
            "capital cost allowance (CCA) instead."
        ),
    ),
    "cca": (
        _("Capital cost allowance claimed"),
        _(
            "Tax allows capital cost allowance (CCA) on the asset classes instead of book "
            "amortization; the claim reduces net income for tax."
        ),
    ),
    "meals_entertainment": (
        _("Half of meals and entertainment removed"),
        _(
            "Only half of meals and entertainment is deductible for tax, so the other half is "
            "removed from the expense."
        ),
    ),
    "fines_penalties": (
        _("Fines and penalties removed"),
        _("Fines and penalties are never deductible for tax, so they are removed."),
    ),
    "income_tax_expense": (
        _("Income tax booked, added back"),
        _(
            "Income tax recorded in the books isn't an expense for tax — it is added back; the "
            "income tax for the year is computed below from net income for tax."
        ),
    ),
    "charitable_donations": (
        _("Donations added back"),
        _(
            "Charitable donations aren't an expense for tax — they are added back and claimed as "
            "a deduction from taxable income (Schedule 2) instead."
        ),
    ),
    "reserves_end": (
        _("Reserve at year end added back"),
        _(
            "A reserve set up in the books (for example for warranties) isn't deductible until it "
            "is actually paid, so the year-end reserve is added back."
        ),
    ),
    "reserves_start": (
        _("Reserve at start of year deducted"),
        _(
            "Last year's reserve was added back then; it is deducted this year so the same "
            "amount isn't taxed twice."
        ),
    ),
    "other_addition": (
        _("Other amount added"),
        _("Another amount the accountant added to net income for tax (see the journal)."),
    ),
    "other_deduction": (
        _("Other amount deducted"),
        _("Another amount the accountant deducted from net income for tax (see the journal)."),
    ),
    "accounting_only": (
        _("Entries in the accounting book only"),
        _(
            "Entries recorded only in the accounting book without a tax category — review them "
            "and choose a Schedule 1 category."
        ),
    ),
    "tax_only": (
        _("Entries in the tax book only"),
        _("Tax adjustments recorded without a Schedule 1 category — review them and choose one."),
    ),
    # Balance sheet
    "capital_assets_at_ucc": (
        _("Assets at undepreciated capital cost"),
        _(
            "Tax shows capital assets at their undepreciated capital cost (UCC) by CCA class "
            "instead of cost less book amortization."
        ),
    ),
    "income_tax_payable": (
        _("Income tax for the year added"),
        _(
            "The income tax computed for the year (and any earlier year's tax not yet paid) is "
            "owed to the government; the books hold it only once it is confirmed and posted."
        ),
    ),
    "income_tax_current_year": (
        _("Income tax for the year deducted"),
        _("This year's earnings are shown after the income tax computed for the year."),
    ),
    "income_tax_earlier_years": (
        _("Earlier years' income tax deducted"),
        _("Earnings of earlier years are shown after the income tax provided for those years."),
    ),
    "one_book_entries": (
        _("Entries in one book only"),
        _(
            "Entries recorded only in the accounting book or only in the tax book (tax "
            "adjustments) — open the book reconciliation to see them."
        ),
    ),
    # Computed lines
    "net_income_for_tax": (
        _("Net income for tax"),
        _(
            "Accounting net income plus the amounts tax doesn't allow, minus the deductions tax "
            "allows — Schedule 1 of the T2 return."
        ),
    ),
    "income_tax": (
        _("Income tax computed"),
        _(
            "Federal and provincial income tax on taxable income, from the corporate tax "
            "computation (small business deduction applied where eligible)."
        ),
    ),
    "net_income_after_tax": (
        _("Net income after tax"),
        _("Net income for tax less the income tax computed for the year."),
    ),
}


def explain(key: str) -> tuple[str, str]:
    """``(label, sentence)`` of a key; a category without its own sentence uses its K-07 name and
    description; an unknown key is returned as its own label with no sentence."""
    found = EXPLANATIONS.get(key)
    if found is not None:
        return str(found[0]), str(found[1])
    from numo9.ledger.tax_categories import LABELS

    seeded = LABELS.get(key)
    if seeded is not None:
        return str(seeded[0]), str(seeded[1])
    from numo9.ledger.models import TaxAdjustmentCategory

    category = TaxAdjustmentCategory.objects.filter(key=key).first()
    if category is not None:
        return str(category.name), str(category.description)
    return key, ""


def annotate(explanations: dict[str, list[dict[str, Any]]]) -> dict[str, list[dict[str, Any]]]:
    """Add ``label`` and ``text`` to every entry (module docstring)."""
    for entries in explanations.values():
        for entry in entries:
            label, text = explain(str(entry.get("category") or ""))
            entry.setdefault("label", label)
            entry["text"] = text
    return explanations


__all__ = ["EXPLANATIONS", "annotate", "explain"]
