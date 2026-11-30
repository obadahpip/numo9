"""Location services (H-03): the default location, its seed and moving the default.

- ``seed_default_location(organisation)`` — the "Main" default location an organisation gets the
  first time it is entitled to Inventory (``numo9.entitlements.activation``; the H-03-T02
  migration seeds organisations already entitled). Idempotent: an organisation that has any live
  location gets nothing. A platform insert (not audited, like the default units): part of turning
  Inventory on, not someone's change.
- ``default_location(organisation)`` — the organisation's default location, seeding "Main" when
  the organisation has none yet (never more than one: partial unique index).
- ``make_default(location)`` — move the default to another active location in one transaction.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import InventoryError, Location, LocationStatus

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
