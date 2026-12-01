"""Fixed-asset validation service (I-01-T06 identity checks, I-01-T07 registration rules).

``asset_errors(asset, registering=None)`` returns ``{field: [ValidationError]}``: every refused
value as a **named field error** — a stable code (``assets.asset.…``) under the field it is about,
so the form shows it under that field. ``FixedAsset.clean()`` raises them together;
``check_registration(asset)`` raises the full registration set for the register action
(I-01-T10) without changing the asset.

Rules for every asset, draft or not (what is entered must be consistent):

- number format and uniqueness, a name, an asset type of the organisation (I-01-T06);
- no negative cost, residual value or opening accumulated amortization;
- the in-service date is not before the purchase date (``in_service_before_purchase``);
- method fields consistent: straight-line takes a useful life and no rate
  (``rate_with_straight_line``), declining balance a rate and no useful life
  (``life_with_declining_balance``); rate 0 < r ≤ 100, life 1 … 1,200 months
  (``check_book_settings``);
- the residual value isn't above the cost; the opening accumulated amortization isn't above the
  amount to amortize (cost − residual);
- the CCA class version is in force on the in-service date (``cca_class_not_in_force``: Class 53
  ended on 31 Dec 2025); AII and immediate expensing only when the class allows them, and not
  both on one asset.

Registration rules (a Registered or Disposed asset, or ``registering=True``): cost above zero,
an in-service date, a complete book method (straight-line needs a useful life —
``useful_life_required``; declining balance a rate — ``book_rate_required``) and a CCA class
(``cca_class_required``). A draft may be incomplete.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from .models import FixedAsset

PREFIX = "assets.asset"
BOOK_FIELDS = ("book_method", "book_rate", "useful_life_months")


def asset_errors(
    asset: FixedAsset, *, registering: bool | None = None
) -> dict[str, list[ValidationError]]:
    """Every rule the asset breaks, by field (module docstring)."""
    from .models import AssetStatus

    errors: dict[str, list[ValidationError]] = {}

    def refuse(field: str, message: Any, code: str) -> None:
        if not code.startswith(f"{PREFIX}."):
            code = f"{PREFIX}.{code}"
        errors.setdefault(field, []).append(ValidationError(message, code=code))

    if registering is None:
        registering = asset.status != AssetStatus.DRAFT
    _identity(asset, refuse)
    _amounts_and_dates(asset, refuse, registering)
    _book(asset, refuse, registering)
    _tax(asset, refuse, registering)
    return errors


def check_registration(asset: FixedAsset) -> None:
    """Raise ``AssetsError`` with every rule the asset breaks for registration."""
    from .models import AssetsError

    errors = asset_errors(asset, registering=True)
    if errors:
        raise AssetsError(errors)


def _identity(asset: FixedAsset, refuse: Any) -> None:
    from .models import ASSET_NUMBER_PATTERN, AssetStatus, FixedAsset

    if not re.match(ASSET_NUMBER_PATTERN, asset.number or ""):
        refuse(
            "number",
            _(
                "Use a short number without spaces that starts with a letter or a digit, "
                "e.g. FA-0012 (20 characters at most)."
            ),
            "number",
        )
    else:
        taken = (
            FixedAsset._base_manager.filter(
                organisation_id=asset.organisation_id,
                number__iexact=asset.number,
                deleted_at__isnull=True,
            )
            .exclude(pk=asset.pk)
            .first()
        )
        if taken is not None:
            refuse(
                "number",
                _("The number %(number)s is already used by %(name)s.")
                % {"number": asset.number, "name": taken.name},
                "number_taken",
            )
    if not asset.name:
        refuse("name", _("Give the asset a name."), "name_required")
    if asset.status not in AssetStatus.values:
        refuse("status", _("Choose draft, registered or disposed."), "status")
    if asset.asset_type_id is None:
        refuse("asset_type", _("Choose the asset type."), "asset_type_required")
    elif (
        asset.asset_type.organisation_id != asset.organisation_id
        or asset.asset_type.deleted_at is not None
    ):
        refuse("asset_type", _("Choose an asset type of this organisation."), "asset_type")
    line = asset.source_bill_line if asset.source_bill_line_id is not None else None
    if line is not None and line.organisation_id != asset.organisation_id:
        refuse("source_bill_line", _("That bill line doesn't exist."), "source_bill_line")


def _amounts_and_dates(asset: FixedAsset, refuse: Any, registering: bool) -> None:
    cost = Decimal(asset.cost if asset.cost is not None else 0)
    residual = Decimal(asset.residual_value if asset.residual_value is not None else 0)
    opening = Decimal(asset.opening_accum_dep if asset.opening_accum_dep is not None else 0)
    if cost < 0:
        refuse("cost", _("Enter a cost of zero or more."), "cost_negative")
    elif registering and cost == 0:
        refuse(
            "cost",
            _("Enter the cost: an asset is registered with a cost above zero."),
            "cost_required",
        )
    if residual < 0:
        refuse("residual_value", _("Enter a residual value of zero or more."), "residual_negative")
    elif cost > 0 and residual > cost:
        refuse(
            "residual_value",
            _("The residual value (%(residual)s) is above the cost (%(cost)s).")
            % {"residual": f"{residual:,.2f}", "cost": f"{cost:,.2f}"},
            "residual_above_cost",
        )
    if opening < 0:
        refuse(
            "opening_accum_dep",
            _("Enter opening accumulated amortization of zero or more."),
            "opening_negative",
        )
    elif cost > 0 and 0 <= residual <= cost and opening > cost - residual:
        refuse(
            "opening_accum_dep",
            _(
                "Opening accumulated amortization (%(opening)s) is more than the amount to "
                "amortize (cost less residual value: %(base)s)."
            )
            % {"opening": f"{opening:,.2f}", "base": f"{cost - residual:,.2f}"},
            "opening_above_depreciable",
        )
    if (
        asset.purchase_date
        and asset.in_service_date
        and asset.in_service_date < asset.purchase_date
    ):
        refuse(
            "in_service_date",
            _("The asset can't be in service before it was bought (%(day)s).")
            % {"day": asset.purchase_date.isoformat()},
            "in_service_before_purchase",
        )
    if registering and asset.in_service_date is None:
        refuse(
            "in_service_date",
            _("Enter the date the asset was put in service: amortization and CCA start then."),
            "in_service_required",
        )


def _book(asset: FixedAsset, refuse: Any, registering: bool) -> None:
    from .models import DepreciationMethod, check_book_settings

    check_book_settings(
        refuse,
        method=asset.book_method,
        rate=asset.book_rate,
        life_months=asset.useful_life_months,
        prefix=PREFIX,
        fields=BOOK_FIELDS,
        complete=registering,
    )
    if asset.book_method == DepreciationMethod.STRAIGHT_LINE and asset.book_rate is not None:
        refuse(
            "book_rate",
            _("Straight-line uses a useful life, not a rate: clear the rate."),
            "rate_with_straight_line",
        )
    if (
        asset.book_method == DepreciationMethod.DECLINING_BALANCE
        and asset.useful_life_months is not None
    ):
        refuse(
            "useful_life_months",
            _("Declining balance uses a rate, not a useful life: clear the useful life."),
            "life_with_declining_balance",
        )


def _tax(asset: FixedAsset, refuse: Any, registering: bool) -> None:
    cca = asset.cca_class if asset.cca_class_id is not None else None
    if cca is None:
        if registering:
            refuse(
                "cca_class",
                _("Choose the CCA class: the tax book needs it to register the asset."),
                "cca_class_required",
            )
        return
    day = asset.in_service_date
    if day is not None and not cca.in_force_on(day):
        refuse(
            "cca_class",
            _("Class %(class_no)s isn't available for property put in service on %(day)s.")
            % {"class_no": cca.class_no, "day": day.isoformat()},
            "cca_class_not_in_force",
        )
    if asset.aii_flag and not cca.aii_eligible:
        refuse(
            "aii_flag",
            _("Class %(class_no)s property doesn't get the Accelerated Investment Incentive.")
            % {"class_no": cca.class_no},
            "aii_not_eligible",
        )
    if asset.immediate_expensing and not cca.immediate_expensing_eligible:
        refuse(
            "immediate_expensing",
            _("Class %(class_no)s property can't be designated for immediate expensing.")
            % {"class_no": cca.class_no},
            "immediate_expensing_not_eligible",
        )
    elif asset.immediate_expensing and asset.aii_flag:
        refuse(
            "immediate_expensing",
            _(
                "Immediate expensing already deducts the full cost: turn off the Accelerated "
                "Investment Incentive, or immediate expensing."
            ),
            "immediate_expensing_with_aii",
        )
