"""Location services (H-03): the default location, its seed and moving the default.

- ``seed_default_location(organisation)`` — the "Main" default location an organisation gets the
  first time it is entitled to Inventory (``numo9.entitlements.activation``; the H-03-T02
  migration seeds organisations already entitled). Idempotent: an organisation that has any live
  location gets nothing. A platform insert (not audited, like the default units): part of turning
  Inventory on, not someone's change.
- ``default_location(organisation)`` — the organisation's default location, seeding "Main" when
  the organisation has none yet (never more than one: partial unique index).
- ``make_default(location)`` — move the default to another active location in one transaction.
- ``archive_location(location, new_default=None)`` (H-03-T07) — archive a location and every
  location inside it, only when none of them holds stock (``LocationHasStock``, 409); archiving
  the default (or a location with the default inside) needs the new default, which must be an
  active location outside it (``DefaultLocationNeeded``, 409). ``restore_location`` brings one
  back.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    DefaultLocationNeeded,
    InventoryError,
    Location,
    LocationStatus,
    StockLevel,
)

#: The location every organisation with Inventory starts with.
DEFAULT_LOCATION_CODE = "MAIN"
DEFAULT_LOCATION_NAME = "Main"


def seed_default_location(organisation: Any, model: Any = None) -> bool:
    """Create the "Main" default location when the organisation has no live location; returns
    whether one was made. ``model`` lets a data migration pass its historical model."""
    model = model or Location
    with org_context(organisation):
        manager = model._base_manager
        if manager.filter(organisation_id=organisation.pk, deleted_at__isnull=True).exists():
            return False
        manager.bulk_create(
            [
                model(
                    organisation_id=organisation.pk,
                    code=DEFAULT_LOCATION_CODE,
                    name=DEFAULT_LOCATION_NAME,
                    is_default=True,
                    status=LocationStatus.ACTIVE,
                    depth=1,
                )
            ],
            ignore_conflicts=True,  # a concurrent seed made it: still one default
        )
        return True


def default_location(organisation: Any) -> Location:
    """The organisation's default location (seeding "Main" for an organisation without any)."""
    with org_context(organisation):
        found = Location._base_manager.filter(
            organisation_id=organisation.pk, is_default=True, deleted_at__isnull=True
        ).first()
        if found is None:
            seed_default_location(organisation)
            found = Location._base_manager.filter(
                organisation_id=organisation.pk, is_default=True, deleted_at__isnull=True
            ).first()
        if found is None:
            raise InventoryError(
                _(
                    "This organisation has no default location. Make one of its locations the "
                    "default."
                ),
                code="inventory.location.no_default",
            )
        return found


@transaction.atomic
def make_default(location: Location) -> Location:
    """Make ``location`` the organisation's default (the previous default stops being it).

    The organisation's locations are locked in id order first, so two people moving the default
    at the same time end with exactly one default."""
    if location.is_archived:
        raise InventoryError.on(
            "is_default",
            _("%(name)s is archived: restore it before making it the default.")
            % {"name": location.name},
            "inventory.location.default_archived",
        )
    with org_context(location.organisation):
        list(
            Location._base_manager.select_for_update()
            .filter(organisation_id=location.organisation_id, deleted_at__isnull=True)
            .order_by("pk")
            .values_list("pk", flat=True)
        )
        for other in Location._base_manager.filter(
            organisation_id=location.organisation_id, is_default=True, deleted_at__isnull=True
        ).exclude(pk=location.pk):
            other.is_default = False
            other.save(update_fields=["is_default", "updated_at"])
        if not location.is_default:
            location.is_default = True
            location.save(update_fields=["is_default", "updated_at"])
    return location


def _lock_locations(organisation_id: int) -> None:
    """Lock the organisation's live locations in id order (default moves, archiving)."""
    list(
        Location._base_manager.select_for_update()
        .filter(organisation_id=organisation_id, deleted_at__isnull=True)
        .order_by("pk")
        .values_list("pk", flat=True)
    )


@transaction.atomic
def archive_location(location: Location, new_default: Location | None = None) -> Location:
    """Archive ``location`` and the active locations inside it (see the module docstring)."""
    with org_context(location.organisation):
        _lock_locations(location.organisation_id)
        location.refresh_from_db()
        if location.is_archived:
            return location
        subtree = [location.pk, *location.descendant_ids()]
        # The stock rows of the subtree are locked too: no change of them lands while archiving.
        list(
            StockLevel._base_manager.select_for_update()
            .filter(location_id__in=subtree)
            .order_by("item_id", "location_id")
            .values_list("pk", flat=True)
        )
        archiving = list(
            Location._base_manager.filter(pk__in=subtree, status=LocationStatus.ACTIVE).order_by(
                "-depth", "pk"
            )
        )
        if any(loc.is_default for loc in archiving):
            _move_default_out(location, subtree, new_default)
        for row in archiving:  # bottom-up: a location is archived after everything inside it
            row.refresh_from_db()
            row.status = LocationStatus.ARCHIVED
            row.save(update_fields=["status", "updated_at"])
        location.refresh_from_db()
    return location


def _move_default_out(location: Location, subtree: list[int], new_default: Location | None) -> None:
    if new_default is None:
        others = Location._base_manager.filter(
            organisation_id=location.organisation_id,
            status=LocationStatus.ACTIVE,
            deleted_at__isnull=True,
        ).exclude(pk__in=subtree)
        if not others.exists():
            raise DefaultLocationNeeded(
                _(
                    "%(name)s holds the default location and there is no other active location. "
                    "Add another location and make it the default before archiving %(name)s."
                )
                % {"name": location.name},
                code="inventory.location.default_needed",
            )
        raise DefaultLocationNeeded(
            _(
                "%(name)s is or holds the default location. Choose the new default location "
                "before archiving it."
            )
            % {"name": location.name},
            code="inventory.location.default_needed",
        )
    new_default.refresh_from_db()
    if (
        new_default.organisation_id != location.organisation_id
        or new_default.pk in subtree
        or new_default.is_archived
        or new_default.deleted_at is not None
    ):
        raise DefaultLocationNeeded(
            _("Choose an active location outside %(name)s as the new default: %(other)s can't be.")
            % {"name": location.name, "other": new_default.name},
            code="inventory.location.default_invalid",
        )
    make_default(new_default)


@transaction.atomic
def restore_location(location: Location) -> Location:
    """Make an archived location active again (its parent must be active)."""
    with org_context(location.organisation):
        location.refresh_from_db()
        if location.is_archived:
            location.status = LocationStatus.ACTIVE
            location.save(update_fields=["status", "updated_at"])
    return location
