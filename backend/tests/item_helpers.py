"""Shared helpers for the items catalog tests (H-01)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from django.db import connection

from numo9.items.models import ItemCategory
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def category(
    organisation: Organisation, name: str, parent: ItemCategory | None = None, **fields: Any
) -> ItemCategory:
    """Create and save a category (runs every save rule)."""
    with org_context(organisation):
        item = ItemCategory(organisation=organisation, name=name, parent=parent, **fields)
        item.save()
        return item


def rls_flags(table: str) -> tuple[bool, bool]:
    """``(relrowsecurity, relforcerowsecurity)`` of ``table``."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = %s", [table]
        )
        row = cursor.fetchone()
    return (bool(row[0]), bool(row[1])) if row else (False, False)


@contextmanager
def ordinary_role() -> Iterator[None]:
    """Run the block as an ordinary database role (no superuser, no BYPASSRLS), so row-level
    security applies to raw SQL (as in tests/test_tenancy_rls.py)."""
    import uuid

    role = f"numo9_items_probe_{uuid.uuid4().hex[:8]}"
    with connection.cursor() as cursor:
        cursor.execute(f"CREATE ROLE {role} NOLOGIN NOSUPERUSER NOBYPASSRLS")
        cursor.execute(f"GRANT USAGE ON SCHEMA public TO {role}")
        cursor.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {role}")
        cursor.execute(f"SET LOCAL ROLE {role}")
    try:
        yield
    finally:
        with connection.cursor() as cursor:
            cursor.execute("RESET ROLE")


def raw_count(table: str) -> int:
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT count(*) FROM {table}")  # noqa: S608
        return int(cursor.fetchone()[0])
