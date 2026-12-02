"""H-09-T03 — ``SalesItemFact`` (org, date, item, location, customer, category, qty_base,
revenue_base, cogs_base, document refs), partitioned by organisation.

Acceptance: the migration applies — the table is ``PARTITION BY HASH (organisation_id)`` with 16
partitions like the journal lines, primary key ``(organisation_id, id)`` from its own sequence;
forced row-level security holds on the parent and on a partition addressed directly; an
organisation's rows land in its hash partition; a cost-correction row moves COGS only."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.inventory import analytics_partitions as partitions
from numo9.inventory.analytics_models import FactDocument, FactKind, SalesItemFact
from numo9.partitioning import children, is_partitioned
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.contact_helpers import contact
from tests.inventory_helpers import tracked_item

pytestmark = pytest.mark.django_db
D = Decimal
TABLE = partitions.TABLE
DAY = dt.date(2026, 11, 2)


def fact(org: Organisation, item: Any, customer: Any, **fields: Any) -> SalesItemFact:
    values: dict[str, Any] = {
        "date": DAY,
        "kind": FactKind.INVOICE,
        "item_type": item.type,
        "qty_base": D("3"),
        "revenue_base": D("60.00"),
        "cogs_base": D("15.00"),
        "document_type": FactDocument.INVOICE,
        "document_id": uuid.uuid4(),
        "line_id": uuid.uuid4(),
        "document_number": "INV-0001",
        **fields,
    }
    with org_context(org):
        made = SalesItemFact(organisation=org, item=item, customer=customer, **values)
        made.save()
        return made


def books(name: str) -> tuple[Organisation, Any, Any]:
    org = Organisation.objects.create(name=name)
    return org, tracked_item(org), contact(org, "Lakeview Hotel", roles=["customer"])


def _homes(org: Organisation) -> set[str]:
    with connection.cursor() as cursor:
        cursor.execute(
            f"SELECT DISTINCT tableoid::regclass::text FROM {TABLE} WHERE organisation_id = %s",  # noqa: S608
            [org.pk],
        )
        return {row[0] for row in cursor.fetchall()}


def _hash_home(org: Organisation) -> str:
    with connection.cursor() as cursor:
        for remainder in range(partitions.PARTITIONS):
            cursor.execute(
                f"SELECT satisfies_hash_partition('{TABLE}'::regclass, %s, %s, %s::bigint)",
                [partitions.PARTITIONS, remainder, org.pk],
            )
            if cursor.fetchone()[0]:
                return partitions.partition_name(remainder)
    raise AssertionError("no partition")


def test_fact_table_is_hash_partitioned_into_sixteen() -> None:
    with connection.cursor() as cursor:
        assert is_partitioned(cursor, TABLE)
        cursor.execute(f"SELECT pg_get_partkeydef('{TABLE}'::regclass)")
        assert cursor.fetchone()[0] == "HASH (organisation_id)"
        assert children(cursor, TABLE) == [f"{TABLE}_p{n:02d}" for n in range(16)]
        cursor.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid = %s::regclass AND contype = 'p'",
            [TABLE],
        )
        assert cursor.fetchone()[0] == "PRIMARY KEY (organisation_id, id)"
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE relname = ANY(%s)",
            [[TABLE, partitions.partition_name(3)]],
        )
        assert cursor.fetchall() == [(True, True), (True, True)]
        assert partitions.convert_to_partitioned(cursor) is False  # converting twice: no-op


def test_a_fact_keeps_its_figures_and_references() -> None:
    org, chair, customer = books("Maple & Pine Supply Co.")
    made = fact(org, chair, customer)
    with org_context(org):
        row = SalesItemFact.objects.get(document_id=made.document_id)
    assert row.id > 0 and row.organisation_id == org.pk
    assert (row.qty_base, row.revenue_base, row.cogs_base) == (D("3"), D("60.00"), D("15.00"))
    assert row.item_type == "tracked" and row.location_id is None


def test_a_cost_correction_moves_cogs_only() -> None:
    org, chair, customer = books("Maple & Pine Supply Co.")
    fact(org, chair, customer, kind=FactKind.COST_ADJUSTMENT, qty_base=0, revenue_base=0)
    with transaction.atomic(), pytest.raises(IntegrityError):
        fact(org, chair, customer, kind=FactKind.COST_ADJUSTMENT)


def test_an_organisations_facts_land_in_its_hash_partition() -> None:
    orgs = [books(f"Client {n} Inc.") for n in range(6)]
    for org, chair, customer in orgs:
        fact(org, chair, customer)
    for org, *_ in orgs:
        assert _homes(org) == {_hash_home(org)}, org.name


def test_rls_holds_on_the_parent_and_on_a_partition_addressed_directly() -> None:
    mine = books("Maple Bakery Inc.")
    theirs = books("Birch Holdings Inc.")
    for org, chair, customer in (mine, theirs):
        fact(org, chair, customer)
    (child,) = _homes(theirs[0])
    role = f"numo9_fact_probe_{uuid.uuid4().hex[:8]}"
    with connection.cursor() as cursor:
        cursor.execute(f"CREATE ROLE {role} NOLOGIN NOSUPERUSER NOBYPASSRLS")
        cursor.execute(f"GRANT USAGE ON SCHEMA public TO {role}")
        cursor.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {role}")
        cursor.execute(f"SET LOCAL ROLE {role}")
        try:
            with org_context(mine[0]):
                cursor.execute(
                    f'SELECT count(*) FROM "{child}" WHERE organisation_id = %s',  # noqa: S608
                    [theirs[0].pk],
                )
                assert cursor.fetchone()[0] == 0
                cursor.execute(f"SELECT count(*) FROM {TABLE}")  # noqa: S608
                assert cursor.fetchone()[0] == 1  # my own row only
        finally:
            cursor.execute("RESET ROLE")
