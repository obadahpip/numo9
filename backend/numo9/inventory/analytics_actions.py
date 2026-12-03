"""Actions on slow and dead stock from the movement analysis (H-10-T06).

**Write-down adjustment draft** (H-04) — ``create_write_downs(organisation, picks, …)``: one
**draft** stock adjustment per location with the system reason *Write-down*, one negative line per
picked item — the whole quantity on hand at the location (the stock level now), or the quantity
typed (more than on hand is refused). Lines of items with nothing on hand are left out (and named
in ``skipped``). Nothing is posted: the drafts open in the adjustment editor, where someone
reviews and posts them (H-04-T11 posts at the costing's cost against the reason's account; batch-
or serial-tracked items need their batches / serial numbers there). Each line carries the
**estimated value** — the quantity × the average unit value of the stock at the location (Σ cost
÷ Σ quantity of its movements); the posted value is the costing method's. The adjustment is an
audited record (created by the user).

**Markdown scenario** — the seam to price scenarios (H-12, "COGS-to-profit & price optimisation"):
``markdown_provider()`` answers the installed provider. Until H-12 exists the provider is
``UnavailableMarkdown``: ``available`` is False (the screen shows the action disabled with its
reason) and ``create_scenario`` refuses with ``inventory.analytics.markdown_unavailable`` (409).
H-12-T09 installs its own provider with ``set_markdown_provider`` (from its ``AppConfig.ready``):
``create_scenario(organisation, picks, user)`` → ``{"id", "href"}`` of a draft scenario holding the
picked items.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from typing import Any, Protocol

from django.db import transaction
from django.db.models import Sum
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    AdjustmentReason,
    InventoryError,
    Location,
    ReasonCode,
    StockAdjustment,
    StockAdjustmentLine,
    StockLevel,
    StockMovement,
)

ZERO = Decimal(0)
LINE_PLACES = Decimal("0.0001")  # StockDocumentLine.quantity has 4 decimals
MAX_PICKS = 500


@dataclass(frozen=True)
class Pick:
    """One item × location picked in the analysis; ``qty`` None = the whole quantity on hand."""

    item_id: int
    location_id: int
    qty: Decimal | None = None


@dataclass
class WriteDownLine:
    item: Any
    qty: Decimal  # positive: the quantity written off
    estimated_value: Decimal


@dataclass
class WriteDownDraft:
    adjustment: StockAdjustment
    location: Location
    lines: list[WriteDownLine] = field(default_factory=list)

    @property
    def estimated_value(self) -> Decimal:
        return sum((line.estimated_value for line in self.lines), Decimal("0.00"))


@dataclass
class WriteDownResult:
    drafts: list[WriteDownDraft] = field(default_factory=list)
    skipped: list[Pick] = field(default_factory=list)


def _refuse(field_name: str, message: str, code: str) -> InventoryError:
    return InventoryError.on(field_name, message, code)


def write_down_reason(organisation: Any) -> AdjustmentReason:
    from .reasons import ensure_reasons

    for reason in ensure_reasons(organisation):
        if reason.code == ReasonCode.WRITE_DOWN and reason.is_active:
            return reason
    raise _refuse(
        "reason",
        _("The Write-down adjustment reason is inactive: turn it back on first."),
        "inventory.analytics.write_down_reason",
    )


def _levels(organisation: Any, picks: list[Pick]) -> dict[tuple[int, int], Decimal]:
    rows = StockLevel._base_manager.filter(
        organisation_id=organisation.pk,
        item_id__in={p.item_id for p in picks},
        location_id__in={p.location_id for p in picks},
    ).values_list("item_id", "location_id", "qty_on_hand")
    return {(i, loc): Decimal(q) for i, loc, q in rows}


def _unit_values(organisation: Any, picks: list[Pick]) -> dict[tuple[int, int], Decimal]:
    rows = (
        StockMovement._base_manager.filter(
            organisation_id=organisation.pk,
            item_id__in={p.item_id for p in picks},
            location_id__in={p.location_id for p in picks},
        )
        .values("item_id", "location_id")
        .annotate(qty=Sum("base_qty"), value=Sum("total_cost"))
        .order_by()
    )
    return {
        (r["item_id"], r["location_id"]): Decimal(r["value"] or 0) / Decimal(r["qty"])
        for r in rows
        if r["qty"]
    }


def create_write_downs(
    organisation: Any,
    picks: list[Pick],
    *,
    date: dt.date,
    reference: str = "",
    user: Any = None,
) -> WriteDownResult:
    """One draft adjustment per location (module docstring); refused when nothing is left."""
    from numo9.items.models import Item

    if not picks:
        raise _refuse("items", _("Choose at least one item."), "inventory.analytics.no_items")
    if len(picks) > MAX_PICKS:
        raise _refuse(
            "items",
            _("Choose at most %(max)s items at a time.") % {"max": MAX_PICKS},
            "inventory.analytics.too_many_items",
        )
    result = WriteDownResult()
    with org_context(organisation), transaction.atomic():
        reason = write_down_reason(organisation)
        levels, values = _levels(organisation, picks), _unit_values(organisation, picks)
        items = {
            i.pk: i
            for i in Item._base_manager.filter(
                organisation_id=organisation.pk, pk__in={p.item_id for p in picks}
            )
        }
        places = {
            loc.pk: loc
            for loc in Location._base_manager.filter(
                organisation_id=organisation.pk, pk__in={p.location_id for p in picks}
            )
        }
        by_location: dict[int, list[tuple[Pick, Decimal]]] = defaultdict(list)
        for pick in picks:
            if pick.item_id not in items or pick.location_id not in places:
                raise _refuse(
                    "items",
                    _("Nothing found for one of the items."),
                    "inventory.analytics.unknown_item",
                )
            held = levels.get((pick.item_id, pick.location_id), ZERO)
            qty = held if pick.qty is None else Decimal(pick.qty)
            qty = qty.quantize(LINE_PLACES, rounding=ROUND_DOWN)
            if pick.qty is not None and (qty <= 0 or qty > held):
                raise _refuse(
                    "qty",
                    _("Write down between 0 and the %(held)s on hand of %(item)s.")
                    % {"held": held.normalize(), "item": items[pick.item_id].code},
                    "inventory.analytics.write_down_qty",
                )
            if qty <= 0:
                result.skipped.append(pick)
                continue
            by_location[pick.location_id].append((pick, qty))
        if not by_location:
            raise _refuse(
                "items",
                _("None of the chosen items has stock on hand to write down."),
                "inventory.analytics.nothing_on_hand",
            )
        creator = user if getattr(user, "is_authenticated", False) else None
        for location_id in sorted(by_location, key=lambda pk: places[pk].code):
            where = places[location_id]
            adjustment = StockAdjustment(
                organisation=organisation,
                date=date,
                location=where,
                reason=reason,
                reference=(reference or _("Write-down from movement analysis"))[:100],
                notes=_("Drafted from Movement & cover (slow and dead stock); review and post."),
                created_by=creator,
            )
            adjustment.save()
            draft = WriteDownDraft(adjustment, where)
            for position, (pick, qty) in enumerate(by_location[location_id]):
                item = items[pick.item_id]
                StockAdjustmentLine(
                    organisation=organisation,
                    adjustment=adjustment,
                    position=position,
                    item=item,
                    quantity=-qty,
                    description=_("Write-down: slow or dead stock"),
                    created_by=creator,
                ).save()
                unit = values.get((pick.item_id, location_id), ZERO)
                draft.lines.append(
                    WriteDownLine(item, qty, (qty * unit).quantize(Decimal("0.01"), ROUND_HALF_UP))
                )
            result.drafts.append(draft)
    return result


# ---- the markdown scenario seam (H-12) ----------------------------------------------------------


class MarkdownProvider(Protocol):
    available: bool

    def create_scenario(self, organisation: Any, picks: list[Pick], user: Any) -> dict[str, Any]:
        """A draft price scenario holding the picked items: ``{"id", "href"}``."""
        ...


class MarkdownUnavailable(InventoryError):
    status_code = 409


class UnavailableMarkdown:
    """The stub until H-12 installs price scenarios (module docstring)."""

    available = False

    def create_scenario(self, organisation: Any, picks: list[Pick], user: Any) -> dict[str, Any]:
        raise MarkdownUnavailable(
            _(
                "Markdown scenarios arrive with price scenarios, which aren't available yet. "
                "Nothing was created."
            ),
            code="inventory.analytics.markdown_unavailable",
        )


_provider: MarkdownProvider = UnavailableMarkdown()


def markdown_provider() -> MarkdownProvider:
    return _provider


def set_markdown_provider(provider: MarkdownProvider) -> MarkdownProvider:
    """Install ``provider`` (H-12-T09); returns the previous one (tests put it back)."""
    global _provider
    previous, _provider = _provider, provider
    return previous


def create_markdown(organisation: Any, picks: list[Pick], user: Any = None) -> dict[str, Any]:
    if not picks:
        raise _refuse("items", _("Choose at least one item."), "inventory.analytics.no_items")
    return markdown_provider().create_scenario(organisation, picks, user)
