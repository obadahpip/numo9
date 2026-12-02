"""Bills of materials (H-08-T03): saving, validating and versioning them.

- ``create_bom(item, effective_from=…, lines=[BomLineInput…], …)`` — a new **draft** version of
  an assembled item's bill (version 1, 2… per item);
- ``update_bom(bom, …)`` — change a draft: its date, notes, labour / overhead defaults and, when
  given, its lines (replaced);
- ``activate(bom)`` — put a draft in force from its effective date (it needs lines; no other
  active version of the item on that date);
- ``new_version(bom)`` — a draft copy of a version (date, labour defaults and lines) to edit:
  an active version is never edited, so the builds made with it keep their bill;
- ``archive(bom)`` / ``delete_draft(bom)``;
- ``bom_in_force(item, date)`` — the active version with the latest effective date on or before
  ``date`` (None when the item has none).

Rules (``validate``, run on every save and on activation, refused with ``InventoryError`` and a
stable ``inventory.bom.…`` code):

- the assembled item is a live **tracked stock** item; so is every component (stock moves only
  for tracked items);
- a component appears once per version, with a quantity above zero (six decimals at most) and a
  scrap % in [0, 100);
- **no self-reference and no cycle across bills** — the assembly can't be its own component,
  and no component may lead back to it through the bills of its own components (A → B → A),
  every version that is not archived (drafts included, since they can be activated) counting.
  The message names the path. Checks of the bill graph run under an organisation-wide advisory
  lock, so two concurrent saves can't close a cycle between them;
- a labour / overhead amount needs the account it is absorbed into (a live account of the
  organisation).
"""

from __future__ import annotations

import datetime as dt
import zlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import IntegrityError, connection, transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .assembly_models import BillOfMaterials, BomLine, BomStatus
from .models import QTY_PLACES, InventoryError
from .stock import item_label

_QUANTUM = Decimal(1).scaleb(-QTY_PLACES)
_UNSET: Any = object()


class BomConflict(InventoryError):
    """A change the bill's state refuses (editing an active version, two active versions on one
    date…) — HTTP 409."""

    status_code = 409


@dataclass(frozen=True)
class BomLineInput:
    """One component of a bill as entered: the item, the quantity per assembled unit in its base
    unit and the scrap %."""

    component: Any
    qty: Any
    scrap_pct: Any = Decimal(0)
    notes: str = ""


def _decimal(value: Any, field: str, message: str) -> Decimal:
    try:
        number = Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        raise InventoryError.on(field, message, "inventory.bom.number") from None
    if not number.is_finite():
        raise InventoryError.on(field, message, "inventory.bom.number")
    return number


def _check_item(item: Any, field: str, what: str) -> None:
    if item is None or getattr(item, "deleted_at", None) is not None or not item.is_tracked:
        raise InventoryError.on(
            field,
            _("The %(what)s must be a tracked stock item.") % {"what": what},
            "inventory.bom.not_tracked",
        )


def _check_account(account: Any, organisation: Any) -> None:
    from numo9.ledger.models import AccountStatus

    if (
        account.organisation_id != organisation.pk
        or account.deleted_at is not None
        or account.status != AccountStatus.ACTIVE
    ):
        raise InventoryError.on(
            "absorption_account",
            _("Choose an active account of this organisation."),
            "inventory.bom.account",
        )


def _lock_graph(organisation: Any) -> None:
    """One change of an organisation's bill graph at a time (transaction-level advisory lock)."""
    key = zlib.crc32(f"inventory.bom-graph:{organisation.pk}".encode())
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [key])


def clean_lines(item: Any, lines: Iterable[BomLineInput]) -> list[BomLineInput]:
    """The lines checked one by one and tidied (quantities as Decimal)."""
    tidy: list[BomLineInput] = []
    seen: set[int] = set()
    for position, row in enumerate(lines, start=1):
        component = row.component
        _check_item(component, "lines", _("component"))
        if component.organisation_id != item.organisation_id:
            raise InventoryError.on(
                "lines", _("Choose a component of this organisation."), "inventory.bom.not_tracked"
            )
        if component.pk == item.pk:
            raise InventoryError.on(
                "lines",
                _("%(item)s can't be a component of its own bill of materials.")
                % {"item": item_label(item)},
                "inventory.bom.self_reference",
            )
        if component.pk in seen:
            raise InventoryError.on(
                "lines",
                _("%(item)s is already a component: change its quantity instead.")
                % {"item": item_label(component)},
                "inventory.bom.duplicate",
            )
        seen.add(component.pk)
        qty = _decimal(row.qty, "lines", _("Enter the quantity of each component."))
        if qty <= 0:
            raise InventoryError.on(
                "lines",
                _("Line %(line)s: enter a quantity above zero.") % {"line": position},
                "inventory.bom.qty",
            )
        if qty != qty.quantize(_QUANTUM):
            raise InventoryError.on(
                "lines",
                _("Line %(line)s: use at most %(places)s decimals.")
                % {"line": position, "places": QTY_PLACES},
                "inventory.bom.qty",
            )
        scrap = _decimal(row.scrap_pct or 0, "lines", _("Enter the scrap percentage as a number."))
        if scrap < 0 or scrap >= 100 or scrap != scrap.quantize(Decimal("0.01")):
            raise InventoryError.on(
                "lines",
                _("Line %(line)s: enter a scrap percentage from 0 to 99.99.") % {"line": position},
                "inventory.bom.scrap",
            )
        tidy.append(BomLineInput(component, qty, scrap, (row.notes or "")[:200]))
    return tidy


def _components_of(organisation: Any, item_ids: Iterable[int]) -> dict[int, set[int]]:
    """item id → the components of its versions that are not archived (deleted ones ignored)."""
    graph: dict[int, set[int]] = {}
    rows = BomLine._base_manager.filter(
        organisation_id=organisation.pk,
        bom__item_id__in=list(item_ids),
        bom__deleted_at__isnull=True,
        deleted_at__isnull=True,
    ).exclude(bom__status=BomStatus.ARCHIVED)
    for item_id, component_id in rows.values_list("bom__item_id", "component_id"):
        graph.setdefault(int(item_id), set()).add(int(component_id))
    return graph


def find_cycle(organisation: Any, item: Any, component_ids: Iterable[int]) -> list[int] | None:
    """The path ``[item, component, …, item]`` (item ids) when one of ``component_ids`` leads
    back to ``item`` through the bills of materials, else None."""
    target = int(item.pk)
    starts = [int(c) for c in component_ids]
    if target in starts:
        return [target, target]
    parents: dict[int, int] = dict.fromkeys(starts, target)
    frontier = list(dict.fromkeys(starts))
    while frontier:
        graph = _components_of(organisation, frontier)
        following: list[int] = []
        for node in frontier:
            for child in sorted(graph.get(node, ())):
                if child == target:
                    chain = [node]
                    while chain[-1] != target:
                        chain.append(parents[chain[-1]])
                    return [*reversed(chain), target]  # item, …, node, item
                if child not in parents:
                    parents[child] = node
                    following.append(child)
        frontier = following
    return None


def check_cycles(organisation: Any, item: Any, component_ids: Iterable[int]) -> None:
    """Refuse a bill of ``item`` with these components when it would close a cycle."""
    from numo9.items.models import Item

    path = find_cycle(organisation, item, component_ids)
    if path is None:
        return
    labels = {row.pk: item_label(row) for row in Item._base_manager.filter(pk__in=set(path))}
    if len(path) == 2:
        raise InventoryError.on(
            "lines",
            _("%(item)s can't be a component of its own bill of materials.")
            % {"item": labels[path[0]]},
            "inventory.bom.self_reference",
        )
    raise InventoryError.on(
        "lines",
        _(
            "This would make %(item)s part of itself (%(path)s). Assemblies are single level: "
            "remove the component that leads back to it."
        )
        % {"item": labels[path[0]], "path": " → ".join(labels[pk] for pk in path)},
        "inventory.bom.cycle",
    )


def validate(item: Any, lines: Sequence[BomLineInput]) -> list[BomLineInput]:
    """All the rules of a bill (module docstring); returns the tidied lines. Call inside the
    saving transaction (the graph lock is held until it ends)."""
    _check_item(item, "item", _("assembled item"))
    tidy = clean_lines(item, lines)
    _lock_graph(item.organisation)
    check_cycles(item.organisation, item, [row.component.pk for row in tidy])
    return tidy


def _check_draft(bom: BillOfMaterials) -> None:
    if bom.status != BomStatus.DRAFT:
        raise BomConflict(
            _(
                "Version %(version)s is %(status)s and can't be changed: create a new version "
                "instead."
            )
            % {"version": bom.version, "status": str(BomStatus(bom.status).label).lower()},
            code="inventory.bom.not_draft",
        )


def _write_lines(bom: BillOfMaterials, lines: Sequence[BomLineInput]) -> None:
    BomLine._base_manager.filter(bom=bom).delete()
    BomLine._base_manager.bulk_create(
        BomLine(
            organisation_id=bom.organisation_id,
            bom=bom,
            position=position,
            component=row.component,
            qty=Decimal(row.qty),
            scrap_pct=Decimal(row.scrap_pct or 0),
            notes=row.notes,
        )
        for position, row in enumerate(lines)
    )


def _set_labour(bom: BillOfMaterials, labour_cost: Any, account: Any) -> None:
    if labour_cost is not _UNSET:
        amount = _decimal(
            labour_cost or 0, "labour_cost", _("Enter the labour / overhead as an amount.")
        )
        if amount < 0:
            raise InventoryError.on(
                "labour_cost",
                _("Labour / overhead can't be negative."),
                "inventory.bom.labour",
            )
        bom.labour_cost = amount.quantize(Decimal("0.000001"))
    if account is not _UNSET:
        if account is not None:
            _check_account(account, bom.organisation)
        bom.absorption_account = account
    if Decimal(bom.labour_cost or 0) > 0 and bom.absorption_account_id is None:
        raise InventoryError.on(
            "absorption_account",
            _("Choose the account the labour / overhead is absorbed into."),
            "inventory.bom.account",
        )


def create_bom(
    item: Any,
    *,
    effective_from: dt.date,
    lines: Sequence[BomLineInput] = (),
    notes: str = "",
    labour_cost: Any = Decimal(0),
    absorption_account: Any = None,
    user: Any = None,
) -> BillOfMaterials:
    """A new draft version of ``item``'s bill (module docstring)."""
    organisation = item.organisation
    with org_context(organisation), transaction.atomic():
        tidy = validate(item, lines)
        bom = BillOfMaterials(
            organisation=organisation,
            item=item,
            effective_from=effective_from,
            notes=notes or "",
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        _set_labour(bom, labour_cost, absorption_account)
        bom.save()
        _write_lines(bom, tidy)
        return bom


def update_bom(
    bom: BillOfMaterials,
    *,
    effective_from: Any = _UNSET,
    notes: Any = _UNSET,
    lines: Sequence[BomLineInput] | None = None,
    labour_cost: Any = _UNSET,
    absorption_account: Any = _UNSET,
) -> BillOfMaterials:
    """Change a draft version; ``lines`` (when given) replace its lines."""
    with org_context(bom.organisation), transaction.atomic():
        locked = BillOfMaterials._base_manager.select_for_update().get(pk=bom.pk)
        _check_draft(locked)
        if lines is not None:
            tidy = validate(locked.item, lines)
        if effective_from is not _UNSET:
            locked.effective_from = effective_from
        if notes is not _UNSET:
            locked.notes = notes or ""
        _set_labour(locked, labour_cost, absorption_account)
        locked.save()
        if lines is not None:
            _write_lines(locked, tidy)
        return locked


def _inputs(bom: BillOfMaterials) -> list[BomLineInput]:
    return [
        BomLineInput(row.component, row.qty, row.scrap_pct, row.notes)
        for row in BomLine._base_manager.filter(bom=bom, deleted_at__isnull=True)
        .select_related("component")
        .order_by("position", "pk")
    ]


def activate(bom: BillOfMaterials) -> BillOfMaterials:
    """Put a draft version in force from its effective date (module docstring)."""
    with org_context(bom.organisation), transaction.atomic():
        locked = (
            BillOfMaterials._base_manager.select_for_update().select_related("item").get(pk=bom.pk)
        )
        _check_draft(locked)
        lines = _inputs(locked)
        if not lines:
            raise InventoryError.on(
                "lines",
                _("Add at least one component before activating the bill."),
                "inventory.bom.empty",
            )
        validate(locked.item, lines)
        _set_labour(locked, _UNSET, _UNSET)
        clash = (
            BillOfMaterials._base_manager.filter(
                organisation_id=locked.organisation_id,
                item_id=locked.item_id,
                status=BomStatus.ACTIVE,
                effective_from=locked.effective_from,
                deleted_at__isnull=True,
            )
            .exclude(pk=locked.pk)
            .first()
        )
        if clash is not None:
            raise BomConflict(
                _(
                    "Version %(version)s is already in force from %(date)s: archive it or choose "
                    "another date."
                )
                % {"version": clash.version, "date": locked.effective_from.isoformat()},
                code="inventory.bom.date_taken",
            )
        locked.status = BomStatus.ACTIVE
        try:
            with transaction.atomic():
                locked.save()
        except IntegrityError:  # a concurrent activation took the date
            raise BomConflict(
                _("Another version is already in force from %(date)s.")
                % {"date": locked.effective_from.isoformat()},
                code="inventory.bom.date_taken",
            ) from None
        return locked


def new_version(
    bom: BillOfMaterials, *, effective_from: dt.date | None = None, user: Any = None
) -> BillOfMaterials:
    """A draft copy of ``bom`` (its date unless ``effective_from``, labour defaults, lines)."""
    with org_context(bom.organisation), transaction.atomic():
        source = BillOfMaterials._base_manager.select_related("item").get(pk=bom.pk)
        return create_bom(
            source.item,
            effective_from=effective_from or source.effective_from,
            lines=_inputs(source),
            notes=source.notes,
            labour_cost=source.labour_cost,
            absorption_account=source.absorption_account,
            user=user,
        )


def archive(bom: BillOfMaterials) -> BillOfMaterials:
    """Take a version out of force (and out of the cycle checks); archived stays archived."""
    with org_context(bom.organisation), transaction.atomic():
        locked = BillOfMaterials._base_manager.select_for_update().get(pk=bom.pk)
        if locked.status == BomStatus.ARCHIVED:
            raise BomConflict(
                _("Version %(version)s is already archived.") % {"version": locked.version},
                code="inventory.bom.archived",
            )
        locked.status = BomStatus.ARCHIVED
        locked.save()
        return locked


def delete_draft(bom: BillOfMaterials) -> None:
    """Delete a draft version (never used: builds take active versions only)."""
    with org_context(bom.organisation), transaction.atomic():
        locked = BillOfMaterials._base_manager.select_for_update().get(pk=bom.pk)
        _check_draft(locked)
        locked.delete()


def bom_in_force(item: Any, date: dt.date) -> BillOfMaterials | None:
    """The active version of ``item``'s bill in force on ``date`` (module docstring)."""
    found: BillOfMaterials | None = (
        BillOfMaterials._base_manager.filter(
            organisation_id=item.organisation_id,
            item_id=item.pk,
            status=BomStatus.ACTIVE,
            effective_from__lte=date,
            deleted_at__isnull=True,
        )
        .order_by("-effective_from", "-version")
        .first()
    )
    return found
