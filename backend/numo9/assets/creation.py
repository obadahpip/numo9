"""New assets start from their asset type (I-01-T11, T12, T14, T20).

``apply_type_defaults(asset)`` fills what the person hasn't chosen from the published
depreciation template for the asset's type when one applies (organisation, then practice:
I-04-T06 — with its convention, residual % and half-year flag too), else from the asset type
(I-01-T04): the book method with its rate or useful life, the convention, and the CCA class —
the version of the type's class number in force on the asset's in-service date (or purchase
date, or today), with the class's half-year rule. Explicit values are kept; a value that doesn't
fit the method (a rate for straight-line) is never added.

``type_for_account(account)`` — the asset type whose cost account is ``account`` (the first by
name when several share it), for assets created from a bill or journal line.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.utils import timezone

from .book import cents
from .models import AssetType, DepreciationMethod, FixedAsset, class_on


@dataclass(frozen=True)
class StartingDefaults:
    """What a new asset of a type starts with: the published depreciation template's row when
    one applies (I-04-T06), else the asset type's own defaults."""

    book_method: str
    book_rate: Decimal | None
    useful_life_months: int | None
    cca_class_no: str
    convention: str | None = None  # None: leave the asset's convention as it is
    half_year_rule: bool | None = None  # None: the CCA class's default
    residual_pct: Decimal = Decimal("0")
    template: Any = None  # the TemplateVersion it came from


def starting_defaults(asset: FixedAsset, day: dt.date) -> StartingDefaults:
    """The template row for the asset's type on ``day`` (organisation → practice), else the
    type's defaults."""
    from .templates import resolve

    kind: AssetType = asset.asset_type
    organisation = getattr(asset, "organisation", None) if asset.organisation_id else None
    found = resolve(organisation, kind, day)
    if found is None:
        return StartingDefaults(
            book_method=kind.default_book_method,
            book_rate=kind.default_book_rate,
            useful_life_months=kind.default_useful_life_months,
            cca_class_no=kind.default_cca_class_no,
        )
    row = found.row
    return StartingDefaults(
        book_method=row.book_method,
        book_rate=row.rate,
        useful_life_months=row.life_months,
        cca_class_no=row.cca_class_no,
        convention=row.convention,
        half_year_rule=row.half_year_rule,
        residual_pct=Decimal(row.residual_pct or 0),
        template=found.version,
    )


def apply_type_defaults(asset: FixedAsset, *, explicit: frozenset[str] = frozenset()) -> None:
    """Fill the asset's book and tax settings from its type — or the published depreciation
    template for its type (I-04) — leaving ``explicit`` fields (the ones the person set) alone."""
    day: dt.date = asset.in_service_date or asset.purchase_date or timezone.localdate()
    defaults = starting_defaults(asset, day)
    if "book_method" not in explicit:
        asset.book_method = defaults.book_method
    if asset.book_method == DepreciationMethod.STRAIGHT_LINE:
        if "useful_life_months" not in explicit and asset.useful_life_months is None:
            asset.useful_life_months = defaults.useful_life_months
        if "book_rate" not in explicit:
            asset.book_rate = None
    else:
        if "book_rate" not in explicit and asset.book_rate is None:
            asset.book_rate = defaults.book_rate
        if "useful_life_months" not in explicit:
            asset.useful_life_months = None
    if defaults.convention and "convention" not in explicit:
        asset.convention = defaults.convention
    if (
        defaults.residual_pct
        and "residual_value" not in explicit
        and not asset.residual_value
        and asset.cost
    ):
        asset.residual_value = cents(Decimal(asset.cost) * defaults.residual_pct / 100)
    if "cca_class" not in explicit and asset.cca_class_id is None and defaults.cca_class_no:
        found = class_on(defaults.cca_class_no, day)
        if found is not None:
            asset.cca_class = found
            if "half_year_rule" not in explicit:
                asset.half_year_rule = (
                    found.half_year_rule
                    if defaults.half_year_rule is None
                    else defaults.half_year_rule
                )


def type_for_account(account: Any) -> AssetType | None:
    """The live asset type whose cost account is ``account``."""
    found: AssetType | None = (
        AssetType._base_manager.filter(
            organisation_id=account.organisation_id,
            cost_account_id=account.pk,
            deleted_at__isnull=True,
        )
        .order_by("name")
        .first()
    )
    return found
