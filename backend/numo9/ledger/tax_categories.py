"""Tax adjustment categories (K-07-T04): the Schedule 1 lines book-tax differences fall under.

``SEED`` lists the categories every organisation picks from on a tax-adjustment journal line (the
T2 Schedule 1 *Net income (loss) for income tax purposes* lines, CRA T2 Corporation Income Tax
Return, Schedule 1). Additions increase net income for tax, deductions decrease it; the
reconciliation itself (K-07-T12) classifies by each difference's effect, the direction here is
the usual one shown in the picker. ``LABELS`` gives the translated name and description of each
seeded key (the stored ``name`` / ``description`` are the English source, for exports and SQL).

``seed_tax_categories`` runs in the data migration and again after every ``migrate`` / test
flush for missing rows (as the GIFI list does, C-01-T04): existing rows are never changed.

``resolve(value)`` turns a ``TaxAdjustmentCategory``, its id or its key into the row (``None`` for
empty) — journal lines name a category by key in the API.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

ADDITION, DEDUCTION = "addition", "deduction"

#: (key, Schedule 1 line, direction, English name, English description)
SEED: tuple[tuple[str, str, str, str, str], ...] = (
    (
        "amortization",
        "104",
        ADDITION,
        "Amortization add-back",
        "Book amortization of tangible and intangible assets, added back for tax.",
    ),
    (
        "cca",
        "403",
        DEDUCTION,
        "Capital cost allowance",
        "Capital cost allowance claimed instead of book amortization.",
    ),
    (
        "meals_entertainment",
        "121",
        ADDITION,
        "Meals and entertainment (50 %)",
        "The non-deductible half of meals and entertainment.",
    ),
    (
        "fines_penalties",
        "128",
        ADDITION,
        "Fines and penalties",
        "Non-deductible fines and penalties.",
    ),
    (
        "income_tax_expense",
        "101",
        ADDITION,
        "Provision for income taxes",
        "Income tax expense in the books, added back.",
    ),
    (
        "charitable_donations",
        "112",
        ADDITION,
        "Charitable donations",
        "Donations deducted in the books; claimed on Schedule 2 instead.",
    ),
    (
        "reserves_end",
        "125",
        ADDITION,
        "Reserves — end of year",
        "Non-deductible reserves from the financial statements at the end of the year.",
    ),
    (
        "reserves_start",
        "414",
        DEDUCTION,
        "Reserves — start of year",
        "Reserves from the financial statements at the start of the year, deducted.",
    ),
    (
        "other_addition",
        "",
        ADDITION,
        "Other additions",
        "Any other amount added to net income for tax.",
    ),
    (
        "other_deduction",
        "",
        DEDUCTION,
        "Other deductions",
        "Any other amount deducted from net income for tax.",
    ),
)

#: key → (translated name, translated description) — the strings makemessages extracts.
LABELS: dict[str, tuple[Any, Any]] = {
    "amortization": (
        _("Amortization add-back"),
        _("Book amortization of tangible and intangible assets, added back for tax."),
    ),
    "cca": (
        _("Capital cost allowance"),
        _("Capital cost allowance claimed instead of book amortization."),
    ),
    "meals_entertainment": (
        _("Meals and entertainment (50 %)"),
        _("The non-deductible half of meals and entertainment."),
    ),
    "fines_penalties": (_("Fines and penalties"), _("Non-deductible fines and penalties.")),
    "income_tax_expense": (
        _("Provision for income taxes"),
        _("Income tax expense in the books, added back."),
    ),
    "charitable_donations": (
        _("Charitable donations"),
        _("Donations deducted in the books; claimed on Schedule 2 instead."),
    ),
    "reserves_end": (
        _("Reserves — end of year"),
        _("Non-deductible reserves from the financial statements at the end of the year."),
    ),
    "reserves_start": (
        _("Reserves — start of year"),
        _("Reserves from the financial statements at the start of the year, deducted."),
    ),
    "other_addition": (_("Other additions"), _("Any other amount added to net income for tax.")),
    "other_deduction": (
        _("Other deductions"),
        _("Any other amount deducted from net income for tax."),
    ),
}


def seed_tax_categories(apps: Any, *, missing_only: bool = True) -> int:
    """Insert the seeded categories that are missing; returns how many were added."""
    model = apps.get_model("ledger", "TaxAdjustmentCategory")
    existing = set(model.objects.values_list("key", flat=True))
    rows = [
        model(
            key=key,
            schedule1_line=line,
            direction=direction,
            name=name,
            description=description,
            sort=(index + 1) * 10,
        )
        for index, (key, line, direction, name, description) in enumerate(SEED)
        if key not in existing
    ]
    model.objects.bulk_create(rows)
    return len(rows)


def resolve(value: Any) -> Any:
    """The ``TaxAdjustmentCategory`` for an instance, an id or a key (``None`` when empty);
    raises ``TaxAdjustmentCategory.DoesNotExist`` for an unknown one."""
    from .models import TaxAdjustmentCategory

    if value is None or value == "":
        return None
    if isinstance(value, TaxAdjustmentCategory):
        return value
    if isinstance(value, int):
        return TaxAdjustmentCategory.objects.get(pk=value)
    return TaxAdjustmentCategory.objects.get(key=str(value))


def as_dict(category: Any) -> dict[str, Any]:
    """A category as the APIs return it (the picker's options)."""
    return {
        "key": category.key,
        "name": str(category.label),
        "description": str(category.help_text),
        "schedule1_line": category.schedule1_line,
        "direction": category.direction,
    }
