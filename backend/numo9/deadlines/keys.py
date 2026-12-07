"""Natural keys of deadlines (O-04-T02): ``<org>:<type>:<registration>:<period>``.

``org`` and ``registration`` are public ids (``-`` without a registration), ``period`` the start of
the period the deadline is for (ISO date) or, for a deadline that has no period, the id of its
source (an engagement, a custom entry). A ``suffix`` keeps two deadlines of one period apart (an
annual filer's instalments ``i1`` … ``i4``; the Revenu Québec remittance ``rq``, as N-07's own
key). The same key as G-09's ``downstream.deadline_key`` and N-07's ``events.natural_key`` for
the deadlines they mark paid.
"""

from __future__ import annotations

import datetime as dt
from typing import Any


def natural_key(
    organisation: Any,
    type_: str,
    registration: Any = None,
    period: dt.date | str | None = None,
    suffix: str = "",
) -> str:
    reg = str(registration.public_id) if registration is not None else "-"
    when = period.isoformat() if isinstance(period, dt.date) else str(period or "-")
    key = f"{organisation.public_id}:{type_}:{reg}:{when}"
    return f"{key}:{suffix}" if suffix else key
