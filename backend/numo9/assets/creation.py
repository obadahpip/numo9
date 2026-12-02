"""New assets start from their asset type (I-01-T11, T12, T14, T20).

``apply_type_defaults(asset)`` fills what the person hasn't chosen from the asset type
(I-01-T04): the book method with its rate or useful life, the convention, and the CCA class —
the version of the type's class number in force on the asset's in-service date (or purchase
date, or today), with the class's half-year rule. Explicit values are kept; a value that doesn't
fit the method (a rate for straight-line) is never added.

``type_for_account(account)`` — the asset type whose cost account is ``account`` (the first by
name when several share it), for assets created from a bill or journal line.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.utils import timezone

from .models import AssetType, DepreciationMethod, FixedAsset, class_on


def apply_type_defaults(asset: FixedAsset, *, explicit: frozenset[str] = frozenset()) -> None:
    """Fill the asset's book and tax settings from its type, leaving ``explicit`` fields (the
    ones the person set) alone."""
    kind: AssetType = asset.asset_type
    if "book_method" not in explicit:
        asset.book_method = kind.default_book_method
    if asset.book_method == DepreciationMethod.STRAIGHT_LINE:
        if "useful_life_months" not in explicit and asset.useful_life_months is None:
            asset.useful_life_months = kind.default_useful_life_months
        if "book_rate" not in explicit:
            asset.book_rate = None
    else:
        if "book_rate" not in explicit and asset.book_rate is None:
            asset.book_rate = kind.default_book_rate
        if "useful_life_months" not in explicit:
            asset.useful_life_months = None
    if "cca_class" not in explicit and asset.cca_class_id is None and kind.default_cca_class_no:
        day: dt.date = asset.in_service_date or asset.purchase_date or timezone.localdate()
        found = class_on(kind.default_cca_class_no, day)
        if found is not None:
            asset.cca_class = found
            if "half_year_rule" not in explicit:
                asset.half_year_rule = found.half_year_rule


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
