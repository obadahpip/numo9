"""The financed asset of a loan (FN-01-T12) — a placeholder until Fixed assets (I-01) merges.

The card links a loan to the asset it financed (the vehicle of a car loan). The I-01 asset model
doesn't exist yet, so the link is stored as the asset's **public id** in
``Loan.financed_asset_ref`` (nullable UUID) rather than a foreign key, and nothing can point at
an asset that isn't there:

- ``ASSET_MODEL`` names the model I-01 is planned to add (``assets.Asset``); ``asset_model()``
  returns it when installed, else None;
- ``resolve_asset(ref)`` finds the asset of the active organisation by public id, and refuses a
  link while Fixed assets isn't installed (``finance.loan.assets_unavailable``) or when no such
  asset exists (``finance.loan.asset_not_found``);
- the API (``financed_asset``) and the editor (a disabled picker) use these.

**Wiring when I-01 merges** (to do in I-01's integration, not here): set ``ASSET_MODEL`` to the
real label if it differs, then a migration adds ``Loan.financed_asset`` (nullable FK, PROTECT),
fills it from ``financed_asset_ref`` by public id and drops the ref column; ``resolve_asset``
then returns the FK target. Until then the column is always empty.
"""

from __future__ import annotations

from typing import Any

from django.apps import apps
from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

ASSET_MODEL = "assets.Asset"


def asset_model() -> Any:
    try:
        return apps.get_model(ASSET_MODEL)
    except (LookupError, ValueError):
        return None


def assets_available() -> bool:
    return asset_model() is not None


def resolve_asset(ref: Any) -> Any:
    """The asset with public id ``ref`` in the active organisation (None for None)."""
    if ref is None:
        return None
    model = asset_model()
    if model is None:
        raise ValidationError(
            {
                "financed_asset": ValidationError(
                    _(
                        "Fixed assets isn't set up yet, so a loan can't be linked to an asset. "
                        "Note the asset under security for now."
                    ),
                    code="finance.loan.assets_unavailable",
                )
            }
        )
    found = model.objects.filter(public_id=ref).first()
    if found is None:
        raise ValidationError(
            {
                "financed_asset": ValidationError(
                    _("This asset doesn't exist in this organisation."),
                    code="finance.loan.asset_not_found",
                )
            }
        )
    return found


def asset_summary(ref: Any) -> dict[str, Any] | None:
    if ref is None:
        return None
    model = asset_model()
    found = model.objects.filter(public_id=ref).first() if model is not None else None
    return {"id": str(ref), "label": str(found) if found is not None else ""}
