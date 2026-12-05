"""GIFI master list (C-01-T04): seed from the CRA list, lookup by code, search.

Source: CRA publication RC4088(E) Rev. 23, *General Index of Financial Information (GIFI)*,
published 2023-08-23 (canada.ca). ``data/gifi_rc4088_rev23.csv`` holds every code of the
balance sheet (1000–3849), other comprehensive income (7000–7020) and income statement
(8000–9999, farming included) with its description, its section and whether it is a total or
computed line (never mapped to an account). The identification lines 0001–0003 are not codes an
account maps to and are left out.

``seed_gifi`` runs in the data migration and again after every ``migrate``/test flush for missing
rows (as the product catalogue does, U-01): rows are never changed by the seed.

**Schedule and sign** (G-07-T01) — every row also records the T2 schedule it is reported on
(``schedule_of``: 100 for the balance sheet 1000–3849, 125 for the income statement 7000–9999,
other comprehensive income included) and how a ledger balance is reported on it (``sign_of``):
+1 = the debit balance is reported positive (assets — contra assets such as accumulated
amortization and the allowance for doubtful accounts then come out negative, which keeps 2599
the plain sum of the asset lines —, cost of sales, expenses, income taxes and the retained-earnings
reductions 3700–3702 dividends and 3741 share redemptions); −1 = the credit balance is reported
positive (liabilities, equity, revenue, other comprehensive income and the computed
profit lines 8519, 9369, 9899, 9970, 9998, 9999). ``fill_attributes`` sets both on existing rows
(migration ``0031``) and the seed sets them on the rows it creates.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from django.db.models import Q

DATA = Path(__file__).resolve().parent / "data" / "gifi_rc4088_rev23.csv"
LIST_VERSION = "RC4088(E) Rev. 23"
PUBLISHED_ON = date(2023, 8, 23)


@dataclass(frozen=True)
class GifiRow:
    code: str
    description: str
    section: str
    is_summary: bool


@lru_cache(maxsize=1)
def published_rows() -> tuple[GifiRow, ...]:
    with DATA.open(encoding="utf-8", newline="") as handle:
        return tuple(
            GifiRow(
                code=row["code"],
                description=row["description"],
                section=row["section"],
                is_summary=row["is_summary"] == "1",
            )
            for row in csv.DictReader(handle)
        )


#: Sections whose debit balance is reported positive (G-07-T01).
DEBIT_SECTIONS = frozenset(
    {
        "current_assets",
        "tangible_capital_assets",
        "intangible_capital_assets",
        "long_term_assets",
        "cost_of_sales",
        "operating_expenses",
        "farm_expenses",
        "extraordinary_items_and_taxes",
    }
)
#: Retained-earnings lines that reduce retained earnings: dividends, share redemptions.
DEBIT_CODES = frozenset({"3700", "3701", "3702", "3741"})
#: Computed profit lines in a debit section that are reported as income (credit positive).
CREDIT_CODES = frozenset({"8519", "9369", "9899", "9970", "9998", "9999"})


def schedule_of(code: str) -> int:
    """100 for a balance-sheet code (below 7000), 125 for the income statement."""
    return 100 if int(code) < 7000 else 125


def sign_of(code: str, section: str) -> int:
    """+1 when the line reports a debit balance as positive, −1 for a credit balance."""
    if code in DEBIT_CODES:
        return 1
    if code in CREDIT_CODES:
        return -1
    return 1 if section in DEBIT_SECTIONS else -1


def _has_attributes(model: Any) -> bool:
    return any(field.name == "sign" for field in model._meta.get_fields())


def seed_gifi(apps: Any, *, missing_only: bool = True) -> int:
    """Create the published codes that are missing; return how many were created."""
    model = apps.get_model("ledger", "GifiCode")
    attributes = _has_attributes(model)  # an older migration's model has no schedule / sign
    existing = set(model.objects.values_list("code", flat=True))
    new = [
        model(
            code=row.code,
            description=row.description,
            section=row.section,
            is_summary=row.is_summary,
            list_version=LIST_VERSION,
            published_on=PUBLISHED_ON,
            **(
                {"schedule": schedule_of(row.code), "sign": sign_of(row.code, row.section)}
                if attributes
                else {}
            ),
        )
        for row in published_rows()
        if row.code not in existing
    ]
    model.objects.bulk_create(new, batch_size=500)
    if attributes:
        fill_attributes(apps)
    return len(new)


def fill_attributes(apps: Any) -> int:
    """Set schedule and sign on rows that don't have them right; return how many changed."""
    model = apps.get_model("ledger", "GifiCode")
    changed = []
    for row in model.objects.all():
        schedule, sign = schedule_of(row.code), sign_of(row.code, row.section)
        if (row.schedule, row.sign) != (schedule, sign):
            row.schedule, row.sign = schedule, sign
            changed.append(row)
    model.objects.bulk_update(changed, ["schedule", "sign"], batch_size=500)
    return len(changed)


def lookup(code: str) -> Any:
    """The ``GifiCode`` for a 4-digit code, or None."""
    from .models import GifiCode

    return GifiCode.objects.filter(code=(code or "").strip()).first()


def search(query: str, *, account_type: str | None = None, limit: int = 20) -> list[Any]:
    """Codes to map an account to, by code prefix or words of the description (GIFI picker).

    Only assignable codes (no totals, not retired); with ``account_type`` only the sections that
    fit that type (an expense account is offered expense codes).
    """
    from .models import TYPE_GIFI_SECTIONS, GifiCode

    queryset = GifiCode.objects.filter(is_summary=False, retired_in="")
    if account_type:
        queryset = queryset.filter(section__in=TYPE_GIFI_SECTIONS[account_type])
    text = (query or "").strip()
    if text.isdigit():
        queryset = queryset.filter(code__startswith=text)
    elif text:
        condition = Q()
        for word in text.split():
            condition &= Q(description__icontains=word)
        queryset = queryset.filter(condition)
    return list(queryset.order_by("code")[:limit])
