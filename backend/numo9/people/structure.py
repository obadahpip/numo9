"""Organisation structure rules (M-02): the department tree.

``check_parent(department, parent)`` — a department can't sit under itself or under one of its own
sub-departments: walking up from the new parent must never reach the department
(``people.department.loop``, "Warehouse can't move under Warehouse North: that would make a
loop."). Parents must be live departments of the same organisation. ``Department.clean`` calls it,
so every save (form, API, drag-and-drop move) is checked; ``move`` is the drag-and-drop service.
The walk is bounded by the number of departments, so even a corrupt loop in the data can't hang.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from .models import Department


def ancestors(department: Department) -> list[Department]:
    """The chain of parents from the nearest up to the top (bounded)."""
    from .models import Department as DepartmentModel

    chain: list[Department] = []
    seen: set[int] = set()
    current = department.parent
    limit = DepartmentModel._base_manager.filter(organisation_id=department.organisation_id).count()
    while current is not None and current.pk not in seen and len(chain) <= limit:
        chain.append(current)
        seen.add(current.pk)
        current = current.parent
    return chain


def check_parent(department: Department, parent: Department | None) -> None:
    from .models import PeopleError

    if parent is None:
        return
    if parent.organisation_id != department.organisation_id or parent.deleted_at is not None:
        raise PeopleError.on(
            "parent",
            _("Choose a live department of this organisation."),
            "people.department.parent",
        )
    if department.pk is None:
        return  # a new department has no sub-departments yet
    if parent.pk == department.pk or any(a.pk == department.pk for a in ancestors(parent)):
        raise PeopleError.on(
            "parent",
            _("%(department)s can't move under %(parent)s: that would make a loop."),
            "people.department.loop",
            department=department.name,
            parent=parent.name,
        )


@transaction.atomic
def move(department: Department, parent: Department | None) -> Department | None:
    """Move a department under ``parent`` (top level when None); returns the old parent (undo)."""
    old = department.parent
    check_parent(department, parent)
    department.parent = parent
    department.full_clean()
    department.save()
    return old


def descendants(department: Department) -> list[Department]:
    """Every department under ``department`` (breadth-first)."""
    from .models import Department as DepartmentModel

    found: list[Department] = []
    frontier = [department.pk]
    seen = {department.pk}
    while frontier:
        children = list(
            DepartmentModel.objects.filter(parent_id__in=frontier, deleted_at__isnull=True)
        )
        frontier = [c.pk for c in children if c.pk not in seen]
        seen.update(frontier)
        found.extend(c for c in children if c.pk in frontier)
    return found
