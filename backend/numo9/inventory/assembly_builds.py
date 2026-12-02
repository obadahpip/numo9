"""Assembly builds (H-08-T05): draft a build, then post it — component issues at cost and a
finished-goods receipt at Σ component cost + labour / overhead, in **one transaction**.

``draft_build(item, quantity=…, location=…, date=…)`` — a draft ``AssemblyBuild`` from the bill
version in force on the date (``bom_in_force``; or the active ``bom=`` given): one line per
component with the quantity per unit and scrap % copied (the bill may change later: the build
keeps what it was made with) and the **needed quantity** (``assembly_rollup.needed``: rounded up
to the component's precision). The labour / overhead defaults to the version's ``labour_cost`` ×
quantity with its absorption account. ``tracking`` (the units made, for a batch- or
serial-tracked assembly) and ``component_tracking`` (``{component id: tracking}``, the batches /
serial numbers to issue) are kept on the build and its lines. ``update_build`` changes a draft
(the lines are re-made when the quantity changes, keeping their tracking).

``post_build(build, user)`` — in one transaction (any refusal rolls everything back):

1. the build is a draft with lines; the assembly is tracked stock; a labour / overhead amount has
   its absorption account;
2. **availability** — every component that may not be back-ordered must have its needed quantity
   on hand at the location, else ``BuildShortage`` (409, ``inventory.build.insufficient``) names
   each short component with on hand and needed (the movement service then re-checks under row
   locks, at the date and every later date);
3. the build takes its number (``BLD-0001``, gap-free);
4. **component issues** — one ``assembly_issue`` movement per line at the costing method's cost
   (H-05), with its batches / serial numbers (H-06; batches default to first-expiry-first-out),
   posted against the **finished good's inventory account**: Dr finished-goods inventory / Cr
   component inventory when the accounts differ, nothing when they are the same account;
5. **labour / overhead** — Dr finished-goods inventory / Cr the absorption account;
6. **finished-goods receipt** — one ``assembly_receipt`` movement of the quantity at Σ component
   cost + labour (unit cost to six decimals, so the receipt's total is that sum to the cent; for
   a very large quantity where no six-decimal unit cost gives the exact cents, a value-only
   revaluation of the receipt carries the difference);
7. the lines take their issue costs; the build its components cost, total, unit cost, journals,
   and becomes Posted.

The GL inventory accounts therefore move by exactly the movements' values (components out,
finished goods in, labour absorbed): GL inventory = valuation (H-04-T17 tie-out).

``unbuild(build, user, reason=…, date=None)`` (H-08-T06) — disassembly of a posted build: every
movement of the build is reversed at its own cost (``MovementService.reverse``: the components
come back to the location with their batches / serial numbers, the finished goods go out — they
must still be on hand there, else 409 — and the build's journals are reversed), on ``date`` (the
build's by default) through the GL lock dates, in one transaction; the build becomes Reversed with
who, when, why. A reason is required; a build is unbuilt once, whole.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.ledger.models import JournalType
from numo9.ledger.services import ACTING, post_journal
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.locks import acting_user
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from . import sources
from .accounts import inventory_account
from .assemblies import bom_in_force
from .assembly_models import (
    AssemblyBuild,
    AssemblyBuildLine,
    BillOfMaterials,
    BomLine,
    BomStatus,
)
from .assembly_rollup import needed, on_hand_at
from .documents import _check_draft, _mark_posted, next_number
from .models import QTY_PLACES, CostBasis, InventoryError, MovementType, StockDocumentStatus
from .movements import MovementLine, MovementService
from .stock import format_qty, item_label
from .tracking import Tracking

BUILD_PREFIX = "BLD-"
ZERO = Decimal(0)
CENT = Decimal("0.01")
COST_QUANTUM = Decimal("0.000001")
_QUANTUM = Decimal(1).scaleb(-QTY_PLACES)
_UNSET: Any = object()


@dataclass(frozen=True)
class Shortage:
    component: Any
    on_hand: Decimal
    needed: Decimal


class BuildShortage(InventoryError):
    """Components short at the build's location (HTTP 409, like insufficient stock)."""

    status_code = 409

    def __init__(self, location: Any, shortages: list[Shortage]) -> None:
        parts = [
            _("%(item)s: %(on_hand)s on hand, %(needed)s needed")
            % {
                "item": item_label(s.component),
                "on_hand": format_qty(max(s.on_hand, ZERO)),
                "needed": format_qty(s.needed),
            }
            for s in shortages
        ]
        super().__init__(
            _(
                "Not enough components at %(location)s — %(list)s. Reduce the quantity, receive "
                "the components first, or allow back-orders for them."
            )
            % {"location": location.name, "list": "; ".join(parts)},
            code="inventory.build.insufficient",
        )
        self.shortages = shortages


def _refuse(message: str, code: str, field: str | None = None) -> InventoryError:
    if field:
        return InventoryError.on(field, message, code)
    return InventoryError(message, code=code)


def _quantity(value: Any, item: Any) -> Decimal:
    from .assembly_rollup import precision_of

    qty = Decimal(str(value))
    if not qty.is_finite() or qty <= 0:
        raise _refuse(_("Build a quantity above zero."), "inventory.build.quantity", "quantity")
    places = min(precision_of(item), QTY_PLACES)
    if qty != qty.quantize(Decimal(1).scaleb(-places)):
        raise _refuse(
            _("Build at most %(places)s decimals of %(item)s.")
            % {"places": places, "item": item_label(item)},
            "inventory.build.quantity",
            "quantity",
        )
    return qty


def _tracking_json(value: Any) -> dict[str, Any]:
    parsed = Tracking.parse(value)
    return parsed.as_json() if parsed is not None else {}


def _check_assembly(item: Any) -> None:
    if item is None or getattr(item, "deleted_at", None) is not None or not item.is_tracked:
        raise _refuse(
            _("Only a tracked stock item can be built."), "inventory.build.not_tracked", "item"
        )


def _bom_for(item: Any, date: dt.date, bom: BillOfMaterials | None) -> BillOfMaterials:
    if bom is not None:
        if bom.item_id != item.pk or bom.status != BomStatus.ACTIVE:
            raise _refuse(
                _("Choose an active bill of materials of %(item)s.") % {"item": item_label(item)},
                "inventory.build.no_bom",
                "bom",
            )
        return bom
    found = bom_in_force(item, date)
    if found is None:
        raise _refuse(
            _("%(item)s has no active bill of materials on %(date)s.")
            % {"item": item_label(item), "date": date.isoformat()},
            "inventory.build.no_bom",
            "bom",
        )
    return found


def _make_lines(
    build: AssemblyBuild, keep: Mapping[int, dict[str, Any]] | None = None
) -> list[AssemblyBuildLine]:
    """(Re)make the build's lines from its bill version and quantity."""
    keep = keep or {}
    AssemblyBuildLine._base_manager.filter(build=build).delete()
    made: list[AssemblyBuildLine] = []
    rows = (
        BomLine._base_manager.filter(bom_id=build.bom_id, deleted_at__isnull=True)
        .select_related("component")
        .order_by("position", "pk")
    )
    for position, row in enumerate(rows):
        line = AssemblyBuildLine(
            organisation_id=build.organisation_id,
            build=build,
            position=position,
            component=row.component,
            qty_per_unit=row.qty,
            scrap_pct=row.scrap_pct,
            needed_qty=needed(row.qty, row.scrap_pct, build.quantity, row.component),
            tracking=_tracking_json(keep.get(row.component_id)),
        )
        line.save()
        made.append(line)
    if not made:
        raise _refuse(_("The bill of materials has no components."), "inventory.build.empty", "bom")
    return made


def _labour(
    build: AssemblyBuild, amount: Any, account: Any, bom: BillOfMaterials, default: bool
) -> None:
    if amount is _UNSET and default:
        amount = (Decimal(bom.labour_cost or 0) * Decimal(build.quantity)).quantize(
            CENT, rounding=ROUND_HALF_UP
        )
    if account is _UNSET and default:
        account = bom.absorption_account
    if amount is not _UNSET:
        value = Decimal(str(amount or 0))
        if not value.is_finite() or value < 0 or value != value.quantize(CENT):
            raise _refuse(
                _("Enter the labour / overhead as an amount of zero or more, to the cent."),
                "inventory.build.labour",
                "labour_amount",
            )
        build.labour_amount = value
    if account is not _UNSET:
        if account is not None:
            from .assemblies import _check_account

            _check_account(account, build.organisation)
        build.absorption_account = account


def draft_build(
    item: Any,
    *,
    quantity: Any,
    location: Any,
    date: dt.date,
    bom: BillOfMaterials | None = None,
    labour_amount: Any = _UNSET,
    absorption_account: Any = _UNSET,
    tracking: Any = None,
    component_tracking: Mapping[int, Any] | None = None,
    reference: str = "",
    notes: str = "",
    user: Any = None,
) -> AssemblyBuild:
    """A draft build (module docstring)."""
    organisation = item.organisation
    with org_context(organisation), transaction.atomic():
        _check_assembly(item)
        chosen = _bom_for(item, date, bom)
        build = AssemblyBuild(
            organisation=organisation,
            item=item,
            bom=chosen,
            location=location,
            date=date,
            quantity=_quantity(quantity, item),
            tracking=_tracking_json(tracking),
            reference=reference or "",
            notes=notes or "",
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        _labour(build, labour_amount, absorption_account, chosen, default=True)
        build.save()
        _make_lines(build, dict(component_tracking or {}))
        return build


def update_build(
    build: AssemblyBuild,
    *,
    quantity: Any = _UNSET,
    location: Any = _UNSET,
    date: Any = _UNSET,
    labour_amount: Any = _UNSET,
    absorption_account: Any = _UNSET,
    tracking: Any = _UNSET,
    component_tracking: Mapping[int, Any] | None = None,
    reference: Any = _UNSET,
    notes: Any = _UNSET,
    version: int | None = None,
) -> AssemblyBuild:
    """Change a draft build; the lines follow the quantity and keep their tracking unless
    ``component_tracking`` replaces it (``{component id: tracking}``)."""
    with org_context(build.organisation), transaction.atomic():
        locked = (
            AssemblyBuild._base_manager.select_for_update(of=("self",))
            .select_related("item", "bom")
            .get(pk=build.pk)
        )
        _check_draft(locked)
        if version is not None and version != locked.version:
            raise InventoryError(
                _("Someone else changed this document since you opened it: reload it."),
                code="inventory.document.conflict",
            )
        if quantity is not _UNSET:
            locked.quantity = _quantity(quantity, locked.item)
        if location is not _UNSET:
            locked.location = location
        if date is not _UNSET:
            locked.date = date
        if tracking is not _UNSET:
            locked.tracking = _tracking_json(tracking)
        if reference is not _UNSET:
            locked.reference = reference or ""
        if notes is not _UNSET:
            locked.notes = notes or ""
        _labour(locked, labour_amount, absorption_account, locked.bom, default=False)
        locked.version += 1
        locked.save()
        keep: dict[int, Any] = {
            line.component_id: line.tracking
            for line in AssemblyBuildLine._base_manager.filter(build=locked)
        }
        keep.update(dict(component_tracking or {}))
        _make_lines(locked, keep)
        return locked


def shortages(build: AssemblyBuild, lines: list[AssemblyBuildLine]) -> list[Shortage]:
    """The components (that may not be back-ordered) short at the build's location."""
    held = on_hand_at([line.component for line in lines], build.location)
    short: list[Shortage] = []
    for line in lines:
        if line.component.backorder_allowed:
            continue
        on_hand = held.get(line.component_id, ZERO)
        if on_hand < Decimal(line.needed_qty):
            short.append(Shortage(line.component, on_hand, Decimal(line.needed_qty)))
    return short


def _exact_unit(qty: Decimal, target: Decimal) -> Decimal:
    """A unit cost (6 decimals) whose total for ``qty`` is ``target`` to the cent when one
    exists near target ÷ qty (always below 10,000 units); else the nearest."""
    from .costing import total_cost

    base = (target / qty).quantize(COST_QUANTUM, rounding=ROUND_HALF_UP)
    for step in (0, 1, -1, 2, -2):
        candidate = base + COST_QUANTUM * step
        if candidate >= 0 and total_cost(qty, candidate) == target:
            return candidate
    return max(base, ZERO)


def post_build(build: AssemblyBuild, user: Any = ACTING) -> AssemblyBuild:
    """Post a draft build (module docstring)."""
    person = acting_user() if user is ACTING else user
    organisation = build.organisation
    with org_context(organisation), transaction.atomic():
        locked: AssemblyBuild = (
            AssemblyBuild._base_manager.select_for_update(of=("self",))
            .select_related("item", "location", "absorption_account")
            .get(pk=build.pk)
        )
        _check_draft(locked)
        item, location = locked.item, locked.location
        _check_assembly(item)
        lines = list(
            AssemblyBuildLine._base_manager.filter(build=locked)
            .select_related("component")
            .order_by("position", "pk")
        )
        if not lines:
            raise _refuse(
                _("The build has no components to issue."), "inventory.build.empty", "bom"
            )
        labour = Decimal(locked.labour_amount or 0)
        account = locked.absorption_account
        if labour > 0 and account is None:
            raise _refuse(
                _("Choose the account the labour / overhead is absorbed into."),
                "inventory.build.account",
                "absorption_account",
            )
        short = shortages(locked, lines)
        if short:
            raise BuildShortage(location, short)
        number = next_number(AssemblyBuild, organisation, BUILD_PREFIX)
        quantity = Decimal(locked.quantity)
        finished_account = inventory_account(item)
        text = f"{number} · {item_label(item)} × {format_qty(quantity)}"
        narration = _("Assembly build %(number)s — %(item)s × %(qty)s") % {
            "number": number,
            "item": item_label(item),
            "qty": format_qty(quantity),
        }
        common: dict[str, Any] = {
            "date": locked.date,
            "source_type": sources.ASSEMBLY_BUILD,
            "source_id": str(locked.public_id),
            "narration": narration,
            "journal_type": JournalType.ADJUSTMENT,
            "module": LockModule.GL,
            "user": person,
        }
        issued = MovementService.record(
            [
                MovementLine(
                    line.component,
                    location,
                    -Decimal(line.needed_qty),
                    MovementType.ASSEMBLY_ISSUE,
                    contra_account=finished_account,
                    source_line_id=str(line.public_id),
                    description=text,
                    tracking=Tracking.parse(line.tracking),
                )
                for line in lines
            ],
            **common,
        )
        components = -sum((Decimal(m.total_cost) for m in issued.movements), ZERO)
        target = components + labour
        labour_entry = None
        if labour > 0:
            assert account is not None  # noqa: S101 — checked above
            label = _("Labour / overhead absorbed — %(build)s") % {"build": text}
            labour_entry = post_journal(
                JournalSpec(
                    date=locked.date,
                    lines=[
                        LineSpec(finished_account, debit=labour, description=label),
                        LineSpec(account, credit=labour, description=label),
                    ],
                    type=JournalType.ADJUSTMENT,
                    narration=narration,
                    source_type=sources.ASSEMBLY_BUILD,
                    source_id=str(locked.public_id),
                ),
                organisation=organisation,
                user=person,
                module=LockModule.GL,
            )
        received = MovementService.record(
            [
                MovementLine(
                    item,
                    location,
                    quantity,
                    MovementType.ASSEMBLY_RECEIPT,
                    unit_cost=_exact_unit(quantity, target),
                    source_line_id=str(locked.public_id),
                    description=text,
                    tracking=Tracking.parse(locked.tracking),
                )
            ],
            **common,
            journal_entry=labour_entry,
        )
        receipt = received.movements[0]
        residual = target - Decimal(receipt.total_cost)
        if residual:
            MovementService.record(
                [
                    MovementLine(
                        item,
                        location,
                        ZERO,
                        MovementType.REVALUATION,
                        description=(_("Rounding of %(build)s") % {"build": text})[:300],
                        total=residual,
                        adjusts=receipt,
                        cost_basis=CostBasis.DOCUMENT,
                    )
                ],
                **common,
            )
        by_line = {m.source_line_id: m for m in issued.movements}
        for line in lines:
            movement = by_line[str(line.public_id)]
            line.unit_cost = movement.unit_cost
            line.total_cost = -Decimal(movement.total_cost)
            line.save(update_fields=["unit_cost", "total_cost", "updated_at"])
        locked.components_cost = components
        locked.total_cost = target
        locked.unit_cost = (target / quantity).quantize(COST_QUANTUM, rounding=ROUND_HALF_UP)
        locked.labour_entry = labour_entry
        _mark_posted(locked, number, person, issued.journal_entry)
        return locked


def unbuild(
    build: AssemblyBuild, user: Any = ACTING, *, reason: str, date: dt.date | None = None
) -> AssemblyBuild:
    """Reverse a posted build (module docstring)."""
    from .sales_hooks import movements_of

    person = acting_user() if user is ACTING else user
    organisation = build.organisation
    with org_context(organisation), transaction.atomic():
        locked: AssemblyBuild = AssemblyBuild._base_manager.select_for_update().get(pk=build.pk)
        if locked.status != StockDocumentStatus.POSTED:
            raise _refuse(
                _("Only a posted build can be unbuilt: %(build)s is %(status)s.")
                % {
                    "build": str(locked),
                    "status": str(StockDocumentStatus(locked.status).label).lower(),
                },
                "inventory.document.not_reversible",
            )
        day = date or locked.date
        MovementService.reverse(
            movements_of(sources.ASSEMBLY_BUILD, str(locked.public_id), organisation),
            date=day,
            reason=reason,
            module=LockModule.GL,
            user=person,
        )
        locked.status = StockDocumentStatus.REVERSED
        locked.reversed_at = timezone.now()
        locked.reversed_by = person if getattr(person, "is_authenticated", False) else None
        locked.reversal_reason = " ".join(reason.split())
        locked.reversal_date = day
        locked.version += 1
        locked.save()
        return locked
