"""The "Register asset" action (I-01-T10): Draft → Registered, posting nothing.

``register_asset(asset, user, bill_line=…, journal_entry=…, line_id=…)`` in one transaction:

1. locks the asset; only a **draft** is registered (``assets.asset.not_draft``);
2. links it to the line its cost was posted by, when given — a bill line (E-02) or a journal
   line (C-02/C-03) — replacing a link it had; ``numo9.assets.links.check_source`` checks the
   line (posted, coded to the type's cost account, not over-allocated);
3. checks the registration rules (``validation.check_registration``: cost above zero,
   in-service date, complete book method, CCA class) — every broken rule as a named field error;
4. sets the status to Registered with ``registered_at`` / ``registered_by``; the save writes the
   field diff (status draft → registered, the link) to the audit log (``AuditedModel``), and the
   named event ``assets.fixed_asset.registered`` records the source (I-01-T15).

Nothing is posted: the cost is already in the GL. The asset and its line show each other
(``FixedAsset.source_bill_line`` ↔ ``BillLine.fixed_assets``, ``FixedAsset.source_entry`` ↔
``JournalEntry.fixed_assets``).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .links import check_source
from .models import AssetsError, AssetStatus, FixedAsset
from .validation import check_registration


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def register_asset(
    asset: FixedAsset,
    user: Any = None,
    *,
    bill_line: Any = None,
    journal_entry: Any = None,
    line_id: int | None = None,
) -> FixedAsset:
    """Register ``asset`` (module docstring); returns the registered asset."""
    from numo9.audit import service as audit

    person = _person(user)
    with org_context(asset.organisation), transaction.atomic():
        locked: FixedAsset = FixedAsset._base_manager.select_for_update().get(pk=asset.pk)
        if locked.deleted_at is not None or locked.status != AssetStatus.DRAFT:
            raise AssetsError.on(
                "status",
                _("%(asset)s is already %(status)s: only a draft is registered.")
                % {
                    "asset": str(locked),
                    "status": str(AssetStatus(locked.status).label).lower(),
                },
                "assets.asset.not_draft",
            )
        if bill_line is not None:
            locked.source_bill_line = bill_line
            locked.source_entry, locked.source_line_id = None, None
        elif journal_entry is not None:
            if line_id is None:
                raise AssetsError.on(
                    "source_entry",
                    _("Choose the journal line that debits the asset's cost."),
                    "assets.asset.source_line_required",
                )
            locked.source_bill_line = None
            locked.source_entry, locked.source_line_id = journal_entry, int(line_id)
        check_source(locked)
        check_registration(locked)
        locked.status = AssetStatus.REGISTERED
        locked.registered_at = timezone.now()
        locked.registered_by = person
        locked.save()
        audit.record(
            "assets.fixed_asset.registered",
            obj=locked,
            changes={"status": [AssetStatus.DRAFT, AssetStatus.REGISTERED]},
            meta=source_meta(locked),
            actor=person,
        )
        return locked


def source_meta(asset: FixedAsset) -> dict[str, Any]:
    """The asset's source for audit meta and the API: ``{"kind": "bill" | "journal" | "",
    …ids}``."""
    if asset.source_bill_line_id is not None and asset.source_bill_line is not None:
        bill = asset.source_bill_line.document
        return {
            "kind": "bill",
            "bill": str(bill.public_id),
            "bill_number": bill.number,
            "bill_line": asset.source_bill_line_id,
        }
    if asset.source_entry_id is not None and asset.source_entry is not None:
        return {
            "kind": "journal",
            "entry": str(asset.source_entry.public_id),
            "entry_number": asset.source_entry.number,
            "line_id": asset.source_line_id,
        }
    return {"kind": ""}
