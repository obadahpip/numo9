"""N-06-T06 acceptance — concurrent generations get distinct file creation numbers.

Threads on PostgreSQL, each with its own connection and transaction, allocate numbers of one
originator at the same moment: every number is different and none is skipped (row lock on the
originator). Transactional (the threads must see each other's commits).
"""

from __future__ import annotations

import threading

import pytest
from django.db import connection, connections, transaction

from numo9.eft import sequence
from numo9.eft.models import EFTOriginator
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.eft_helpers import originator

THREADS = 8
PER_THREAD = 10


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="row locks need PostgreSQL")
def test_concurrent_generations_get_distinct_numbers() -> None:
    org = Organisation.objects.create(name="Busy Payroll Ltd.")
    row = originator(org)
    other = originator(org, name="TD payroll", institution="004", is_default=False)
    numbers: list[int] = []
    other_numbers: list[int] = []
    errors: list[BaseException] = []
    lock = threading.Lock()
    start = threading.Barrier(THREADS)

    def worker(n: int) -> None:
        try:
            start.wait()
            with org_context(org):
                for _ in range(PER_THREAD):
                    target = other if n == 0 else row
                    with transaction.atomic():  # one file per transaction
                        number = sequence.allocate(target)
                    with lock:
                        (other_numbers if n == 0 else numbers).append(number)
        except BaseException as error:  # reported below
            errors.append(error)
        finally:
            connections.close_all()

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    total = (THREADS - 1) * PER_THREAD
    assert len(numbers) == len(set(numbers)) == total
    assert sorted(numbers) == list(range(1, total + 1))
    assert sorted(other_numbers) == list(range(1, PER_THREAD + 1))  # its own sequence
    with org_context(org):
        assert EFTOriginator.objects.get(pk=row.pk).last_file_number == total
