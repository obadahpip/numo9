"""``inventory_salesitemfact`` hash-partitioned by organisation, 16 partitions (H-09-T03).

The layout of the journal lines (``numo9.ledger.partitions``, ADR-0003 §5) and of the loan
schedule lines (``numo9.finance.partitions``): children ``inventory_salesitemfact_p00`` … ``p15``
(``FOR VALUES WITH (MODULUS 16, REMAINDER n)``). Every query is per organisation (scoped manager +
RLS), so it reads exactly one partition; the organisation RLS policy applies on the parent and on
every partition (``numo9.partitioning``).
"""

from __future__ import annotations

from typing import Any

from numo9.partitioning import rebuild_as_partitioned

TABLE = "inventory_salesitemfact"
PARTITIONS = 16


def partition_name(remainder: int) -> str:
    return f"{TABLE}_p{remainder:02d}"


def create_children(cursor: Any) -> None:
    for remainder in range(PARTITIONS):
        cursor.execute(
            f'CREATE TABLE "{partition_name(remainder)}" PARTITION OF "{TABLE}" '
            f"FOR VALUES WITH (MODULUS {PARTITIONS}, REMAINDER {remainder})"
        )


def convert_to_partitioned(cursor: Any) -> bool:
    """Rebuild the fact table as the hash-partitioned parent; False if already done."""
    return rebuild_as_partitioned(cursor, TABLE, "HASH (organisation_id)", create_children)
