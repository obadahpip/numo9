"""File creation numbers (N-06-T06) — docs/payments/cpa005.md §6.

``allocate(originator)`` → the originator's next file creation number, 1–9999 (after 9999 back
to 1). It must run inside the transaction that stores the file: the originator row is locked
(``SELECT … FOR UPDATE``), so two generations at the same moment wait for each other and get
different numbers, and a generation that fails rolls its number back.

Numbers another part of Numo9 has already sent under the same originator ID are skipped:
``USED_NUMBER_SOURCES`` holds callables ``(originator) → set of numbers`` (N-06-T11 registers
the E-06 payment batches of the same bank account and originator ID), so a bank never receives
one number twice. ``peek(originator)`` shows the next number without taking it.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _

from .models import EFTError, EFTOriginator

LAST = 9999

#: Other users of the originator ID: ``(originator) → numbers already sent`` (N-06-T11).
USED_NUMBER_SOURCES: list[Callable[[EFTOriginator], set[int]]] = []


def used_elsewhere(originator: EFTOriginator) -> set[int]:
    used: set[int] = set()
    for source in USED_NUMBER_SOURCES:
        used |= {int(n) for n in source(originator) if n}
    return used


def _next(last: int, used: set[int]) -> int:
    for step in range(1, LAST + 1):
        number = (last + step - 1) % LAST + 1
        if number not in used:
            return number
    raise EFTError.on(  # pragma: no cover — all 9999 numbers taken elsewhere
        "file_creation_number",
        _("Every file creation number of this originator is in use."),
        "eft.sequence.exhausted",
    )


def peek(originator: EFTOriginator) -> int:
    return _next(int(originator.last_file_number or 0), used_elsewhere(originator))


def allocate(originator: EFTOriginator, user: Any = None) -> int:
    """Take the next number under a row lock (module docstring)."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("allocate() runs inside the transaction that stores the file")
    locked = EFTOriginator.objects.select_for_update().get(pk=originator.pk)
    number = _next(int(locked.last_file_number or 0), used_elsewhere(locked))
    locked.last_file_number = number
    locked.save(update_fields=["last_file_number", "updated_at"])
    originator.last_file_number = number
    return number
