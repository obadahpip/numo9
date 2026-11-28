"""Item category tree reads (H-01-T02).

``ordered_tree(organisation)`` — every live category of the organisation in display order:
depth first, siblings by ``sort`` then name (case ignored), each with its full name
("Hardware › Fasteners › Screws"). One query; the tree is small (hundreds of rows at most).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from django.db.models.functions import Lower

from .models import ItemCategory

SEPARATOR = " › "


@dataclass(frozen=True)
class TreeNode:
    category: ItemCategory
    depth: int
    full_name: str


def ordered_tree(organisation: Any) -> list[TreeNode]:
    rows = list(
        ItemCategory._base_manager.filter(organisation=organisation, deleted_at__isnull=True)
        .order_by("sort", Lower("name"), "pk")
        .select_related(None)
    )
    children: dict[int | None, list[ItemCategory]] = defaultdict(list)
    for row in rows:
        children[row.parent_id].append(row)
    result: list[TreeNode] = []

    def walk(parent_id: int | None, prefix: str) -> None:
        for category in children.get(parent_id, []):
            full_name = f"{prefix}{SEPARATOR}{category.name}" if prefix else category.name
            result.append(TreeNode(category, category.depth, full_name))
            walk(category.pk, full_name)

    walk(None, "")
    return result


def full_name(category: ItemCategory) -> str:
    """ "Hardware › Fasteners › Screws" for ``category`` (one query for the ancestors)."""
    ids = category.ancestor_public_ids()
    names = dict(
        ItemCategory._base_manager.filter(
            organisation_id=category.organisation_id,
            public_id__in=ids,
        ).values_list("public_id", "name")
    )
    by_hex = {key.hex: name for key, name in names.items()}
    return SEPARATOR.join([*(by_hex[i] for i in ids if i in by_hex), category.name])
