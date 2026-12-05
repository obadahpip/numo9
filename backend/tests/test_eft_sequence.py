"""N-06-T06 — file creation number sequence per originator (locked increment).

The acceptance test (concurrent generations get distinct numbers, threads on PostgreSQL) is in
tests/test_eft_sequence_concurrency.py (transactional). Here: numbers follow one another from
0001, each originator its own sequence, 9999 wraps to 1, numbers used elsewhere under the same
originator ID are skipped, a failed generation gives its number back, allocation needs the
file's transaction, peek doesn't take a number, allocations aren't field-diff audited.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from django.db import transaction

from numo9.audit.models import AuditEvent
from numo9.eft import sequence
from numo9.eft.models import EFTOriginator
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.eft_helpers import originator

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def take(row: EFTOriginator) -> int:
    with org_context(row.organisation), transaction.atomic():
        return sequence.allocate(row)


def test_numbers_follow_one_another_per_originator(org: Organisation) -> None:
    rbc = originator(org)
    td = originator(org, name="TD payroll", institution="004", is_default=False)
    assert [take(rbc) for _ in range(3)] == [1, 2, 3]
    assert take(td) == 1
    rbc.refresh_from_db()
    assert rbc.last_file_number == 3 and sequence.peek(rbc) == 4
    assert take(rbc) == 4


def test_wraps_after_9999(org: Organisation) -> None:
    row = originator(org)
    with org_context(org):
        EFTOriginator.objects.filter(pk=row.pk).update(last_file_number=9998)
    row.refresh_from_db()
    assert [take(row) for _ in range(3)] == [9999, 1, 2]


@pytest.fixture
def used_elsewhere() -> Iterator[set[int]]:
    used: set[int] = set()

    def source(row: EFTOriginator) -> set[int]:
        return used

    sequence.USED_NUMBER_SOURCES.append(source)
    yield used
    sequence.USED_NUMBER_SOURCES.remove(source)


def test_numbers_used_elsewhere_are_skipped(org: Organisation, used_elsewhere: set[int]) -> None:
    row = originator(org)
    used_elsewhere.update({1, 2, 4})
    assert sequence.peek(row) == 3
    assert [take(row), take(row)] == [3, 5]


def test_failed_generation_gives_its_number_back(org: Organisation) -> None:
    row = originator(org)
    assert take(row) == 1
    with pytest.raises(RuntimeError), org_context(org), transaction.atomic():
        assert sequence.allocate(row) == 2
        raise RuntimeError("the file failed to build")
    row.refresh_from_db()
    assert row.last_file_number == 1 and take(row) == 2


def test_allocation_needs_the_files_transaction(org: Organisation) -> None:
    row = originator(org)
    connection = transaction.get_connection()
    atomic = connection.in_atomic_block
    connection.in_atomic_block = False  # as in autocommit (the test itself runs in a transaction)
    try:
        with pytest.raises(RuntimeError), org_context(org):
            sequence.allocate(row)
    finally:
        connection.in_atomic_block = atomic


def test_allocations_are_not_diffed_in_the_audit_log(org: Organisation) -> None:
    row = originator(org)
    take(row)
    with org_context(org):
        updates = AuditEvent.objects.filter(
            object_type="eft.EFTOriginator", action__endswith="updated"
        )
        assert not [e for e in updates if "last_file_number" in e.changes]
