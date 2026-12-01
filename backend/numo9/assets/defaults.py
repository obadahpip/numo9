"""Default asset types of the Canadian chart template (I-01-T05).

When an organisation's chart is loaded from the ``ca_v1`` template (C-01, ``load_template``) it
also gets six asset types, one per **depreciable** fixed-asset account of the template, each tied
to the template's cost, accumulated-amortization and amortization-expense accounts — so the
register is linked to the chart from day one (gap #34) and opens without set-up:

==============================  ===============  ======================  =====  ==========
type                            cost / accum.    expense                 CCA    book default
==============================  ===============  ======================  =====  ==========
Furniture and fixtures          1620 / 1621      6500 Amortization of    8      SL 10 years
Computer equipment              1630 / 1631      tangible assets         50     SL 3 years
Vehicles                        1640 / 1641      (all six)               10     SL 5 years
Leasehold improvements          1660 / 1661                              13     SL 5 years
Buildings                       1610 / 1611                              1      SL 40 years
Machinery and equipment         1650 / 1651                              8      SL 10 years
==============================  ===============  ======================  =====  ==========

The five types the plan names come first; the sixth is **Machinery and equipment**: the
template's only other depreciable fixed-asset account (1650, with its accumulated account 1651).
It maps to Class 8, the general class for equipment; manufacturing and processing machinery is
Class 43 (Class 53 for acquisitions before 2026) and is chosen on the asset. Land (1600) gets no
type: it is not amortized and has no accumulated-amortization account (GIFI 1600 is
non-depreciable). Intangibles (software, licences, 1720–1751 with 6510) are not fixed assets of
the default set; an organisation can add a type for them (an Intangible asset cost account is
accepted). The template already has every account the six types need — the accumulated accounts
1611 … 1661 and 6500 — so nothing is added to the chart. Leasehold improvements default to five
years, the shortest Class 13 term; each asset sets its own lease term.

Accounts are found by their template row (``Account.template_ref`` = ``ca_v1:1620``), which
survives renumbering. ``install_default_asset_types`` is idempotent: a type is recognised by its
``template_key`` (renaming it doesn't matter), existing types are never changed, and a type whose
accounts are missing from the chart (deleted, or a chart not loaded from the template) is skipped
and reported. ``unmapped_fixed_asset_accounts`` lists the depreciable fixed-asset accounts no
asset type points at (0 on a fresh organisation).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import transaction

from .models import AssetType, DepreciationMethod

TEMPLATE = "ca_v1"

#: GIFI codes of fixed assets that are never amortized (land).
NON_DEPRECIABLE_GIFI = frozenset({"1600"})


@dataclass(frozen=True)
class DefaultType:
    key: str
    name: str
    cost: str
    accum: str
    expense: str
    cca_class_no: str
    life_months: int


DEFAULT_TYPES: tuple[DefaultType, ...] = (
    DefaultType("furniture", "Furniture and fixtures", "1620", "1621", "6500", "8", 120),
    DefaultType("computer", "Computer equipment", "1630", "1631", "6500", "50", 36),
    DefaultType("vehicles", "Vehicles", "1640", "1641", "6500", "10", 60),
    DefaultType("leasehold", "Leasehold improvements", "1660", "1661", "6500", "13", 60),
    DefaultType("building", "Buildings", "1610", "1611", "6500", "1", 480),
    DefaultType("machinery", "Machinery and equipment", "1650", "1651", "6500", "8", 120),
)


@dataclass
class InstallResult:
    created: list[AssetType]
    skipped: list[str]  # keys of default types whose accounts the chart lacks


def install_default_asset_types(organisation: Any, *, actor: Any = None) -> InstallResult:
    """Create the default asset types the organisation doesn't have yet (module docstring)."""
    from numo9.audit.batch import audit_batch
    from numo9.ledger.models import Account
    from numo9.tenancy.context import org_context

    result = InstallResult(created=[], skipped=[])
    with org_context(organisation), transaction.atomic():
        existing = set(
            AssetType._base_manager.filter(
                organisation=organisation, deleted_at__isnull=True
            ).values_list("template_key", flat=True)
        )
        missing = [d for d in DEFAULT_TYPES if d.key not in existing]
        if not missing:
            return result
        refs = {f"{TEMPLATE}:{code}" for d in missing for code in (d.cost, d.accum, d.expense)}
        accounts = {
            a.template_ref: a
            for a in Account._base_manager.filter(
                organisation=organisation,
                template_ref__in=refs,
                deleted_at__isnull=True,
                status="active",
            )
        }
        taken_names = {
            name.lower()
            for name in AssetType._base_manager.filter(
                organisation=organisation, deleted_at__isnull=True
            ).values_list("name", flat=True)
        }
        with audit_batch(
            "Default asset types created",
            organisation=organisation,
            meta={"chart_template": TEMPLATE, "asset_types": [d.key for d in missing]},
        ):
            for default in missing:
                cost, accum, expense = (
                    accounts.get(f"{TEMPLATE}:{code}")
                    for code in (default.cost, default.accum, default.expense)
                )
                if cost is None or accum is None or expense is None:
                    result.skipped.append(default.key)
                    continue
                name = default.name
                if name.lower() in taken_names:  # the organisation made its own first
                    result.skipped.append(default.key)
                    continue
                row = AssetType(
                    organisation=organisation,
                    name=name,
                    cost_account=cost,
                    accum_dep_account=accum,
                    dep_expense_account=expense,
                    default_book_method=DepreciationMethod.STRAIGHT_LINE,
                    default_useful_life_months=default.life_months,
                    default_cca_class_no=default.cca_class_no,
                    template_key=default.key,
                )
                row.created_by = actor if getattr(actor, "is_authenticated", False) else None
                row.save()
                result.created.append(row)
    return result


def on_chart_loaded(organisation: Any) -> None:
    """Chart-template hook (``numo9.ledger.template.CHART_LOADED``): the default asset types
    come with the chart, in the same transaction."""
    install_default_asset_types(organisation)


def unmapped_fixed_asset_accounts(organisation: Any) -> list[Any]:
    """Active depreciable Fixed-asset accounts that no live asset type uses as its cost
    account (land excluded) — the register is tied to the chart when this is empty."""
    from numo9.ledger.models import Account, AccountSubtype

    used = AssetType._base_manager.filter(
        organisation=organisation, deleted_at__isnull=True
    ).values("cost_account_id")
    return list(
        Account._base_manager.filter(
            organisation=organisation,
            subtype=AccountSubtype.FIXED_ASSET,
            status="active",
            deleted_at__isnull=True,
        )
        .exclude(gifi__code__in=NON_DEPRECIABLE_GIFI)
        .exclude(pk__in=used)
        .order_by("code")
    )
