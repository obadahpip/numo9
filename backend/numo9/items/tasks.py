"""Background jobs of the items catalog (H-01-T22)."""

from __future__ import annotations

from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import org_job

from .bulk_edit import apply_bulk


@org_job(name="numo9.items.bulk_edit", queue=DEFAULT, max_retries=0, atomic=False)
def run_items_bulk_edit(
    *, org_id: str, action: str, items: list[str], values: dict[str, Any]
) -> dict[str, Any]:
    """Bulk edit of items: one result row per item (``numo9.items.bulk_edit``)."""
    return apply_bulk(action, items, values)
