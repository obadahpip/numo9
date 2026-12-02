"""Create an asset from a document in the inbox (I-01-T12, A-06 "create from file").

The documents inbox offers "Create a fixed asset" on every clean document (``numo9.files.actions``
action ``asset``): it opens the asset form beside the document
(``/o/<org>/accounting/fixed-assets/new?document=<id>``), and saving calls
``create_from_document(document, user, values)``, which in one transaction:

1. refuses a document that isn't clean yet (being scanned, quarantined:
   ``assets.asset.document_not_clean``) or is deleted;
2. builds a **draft** asset from the prefill — ``prefill(document)``: what the file tells us
   (its name without the extension as the asset's name, the day it arrived as the purchase
   date) overlaid by every registered extractor (``register_prefill``: E-05's document
   extraction adds the supplier's date, amount and description when it is available) — and
   then by what the person typed (``values`` win);
3. takes the asset type from ``values`` or the organisation's first type and fills the book and
   tax defaults from it (``creation.apply_type_defaults``);
4. attaches the document to the new asset (A-06 ``attach``: the file shows on the asset and the
   asset in the file's links).
"""

from __future__ import annotations

import re
import zoneinfo
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .creation import apply_type_defaults
from .models import AssetsError, AssetType, FixedAsset

#: Extractors adding to the prefill: ``fn(document) -> {field: value}`` (E-05 registers one).
PREFILLERS: list[Callable[[Any], dict[str, Any]]] = []
#: Fields an extractor or the person may set on the new asset.
PREFILL_FIELDS = frozenset(
    {
        "name",
        "number",
        "asset_type",
        "serial_number",
        "location",
        "purchase_date",
        "in_service_date",
        "cost",
        "residual_value",
        "book_method",
        "book_rate",
        "useful_life_months",
        "convention",
        "cca_class",
        "half_year_rule",
        "aii_flag",
        "immediate_expensing",
        "opening_accum_dep",
    }
)


def register_prefill(extractor: Callable[[Any], dict[str, Any]]) -> None:
    if extractor not in PREFILLERS:
        PREFILLERS.append(extractor)


def name_from_file(file_name: str) -> str:
    """``"dell-laptop_invoice 2026.pdf"`` → ``"Dell laptop invoice 2026"``."""
    stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", file_name or "")
    words = " ".join(re.sub(r"[_\-]+", " ", stem).split())
    return (words[:1].upper() + words[1:])[:200]


def prefill(document: Any) -> dict[str, Any]:
    """The asset values a document suggests (module docstring)."""
    try:
        zone = zoneinfo.ZoneInfo(document.organisation.time_zone or "America/Toronto")
    except (zoneinfo.ZoneInfoNotFoundError, ValueError):
        zone = zoneinfo.ZoneInfo("America/Toronto")
    values: dict[str, Any] = {
        "name": name_from_file(document.name),
        "purchase_date": document.created_at.astimezone(zone).date(),
    }
    for extractor in PREFILLERS:
        for key, value in (extractor(document) or {}).items():
            if key in PREFILL_FIELDS and value not in (None, ""):
                values[key] = value
    return values


def create_from_document(
    document: Any, user: Any = None, values: dict[str, Any] | None = None
) -> FixedAsset:
    """A draft asset made from ``document``, with the document attached (module docstring)."""
    from numo9.files.attachments import attach
    from numo9.files.models import DocumentStatus

    person = user if getattr(user, "is_authenticated", False) else None
    typed = {k: v for k, v in (values or {}).items() if k in PREFILL_FIELDS}
    with org_context(document.organisation), transaction.atomic():
        if document.deleted_at is not None or document.status != DocumentStatus.CLEAN:
            raise AssetsError.on(
                "document",
                _("Wait until the file has been checked for viruses."),
                "assets.asset.document_not_clean",
            )
        fields = {**prefill(document), **typed}
        kind = fields.pop("asset_type", None) or AssetType.objects.order_by("name").first()
        if kind is None:
            raise AssetsError.on(
                "asset_type",
                _("Add an asset type first: it says where the asset's cost is kept."),
                "assets.asset.asset_type_required",
            )
        if fields.get("in_service_date") is None and fields.get("purchase_date") is not None:
            fields["in_service_date"] = fields["purchase_date"]
        if "cost" in fields:
            fields["cost"] = Decimal(fields["cost"])
        asset = FixedAsset(
            organisation=document.organisation, asset_type=kind, created_by=person, **fields
        )
        apply_type_defaults(asset, explicit=frozenset(typed))
        asset.save()
        attach(document, "assets.FixedAsset", asset.public_id, user=person)
        return asset
