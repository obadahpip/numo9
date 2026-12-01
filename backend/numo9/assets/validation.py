"""Fixed-asset validation (I-01-T06 basics; the registration rules arrive with I-01-T07).

``asset_errors(asset)`` returns ``{field: [ValidationError]}`` — every error with a stable code
(``assets.asset.…``) under the field it is about; ``FixedAsset.clean()`` raises them together.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from .models import FixedAsset

PREFIX = "assets.asset"


def asset_errors(asset: FixedAsset) -> dict[str, list[ValidationError]]:
    from .models import ASSET_NUMBER_PATTERN, AssetStatus, FixedAsset

    errors: dict[str, list[ValidationError]] = {}

    def refuse(field: str, message: Any, code: str) -> None:
        errors.setdefault(field, []).append(ValidationError(message, code=f"{PREFIX}.{code}"))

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
    return errors
