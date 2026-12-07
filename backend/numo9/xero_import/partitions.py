"""``xero_import_importrow`` hash-partitioned by batch, 16 partitions (T-01-T05).

Children ``xero_import_importrow_p00`` … ``p15`` (``FOR VALUES WITH (MODULUS 16, REMAINDER n)``),
the layout of the journal lines (``numo9.ledger.partitions``) keyed on the batch instead of the
organisation: one migration's rows — up to hundreds of thousands — live in one partition and every
query (the parser, the review, the dry run) names its batch. The organisation RLS policy applies
on the parent and on every partition (``numo9.partitioning``).
"""

from __future__ import annotations

from typing import Any

from numo9.partitioning import rebuild_as_partitioned

TABLE = "xero_import_importrow"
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
    """Rebuild the row table as the hash-partitioned parent; False if already done."""
    return rebuild_as_partitioned(cursor, TABLE, "HASH (batch_id)", create_children)
