"""Loader step — post the opening balances once they and the open documents are in (part of
the opening balances, T-01-T33 … T35; needed by every later loader).

After the trial balance (T-01-T33) and the open receivables / payables (T-01-T34, T35) are in
the C-05 session, the session is **finalised through C-05** (``conversion.finalise.finalise``):
one opening journal through the posting engine, the receivable / payable lines per contact of
the open documents. So the payments, bank lines and journals loaded next start from the
opening balances (a payment out of the bank sees the opening bank balance; the cash guard
doesn't misfire) and the tie-out (T-01-T45) compares like with like.

Nothing is forced: when C-05 refuses — the trial balance doesn't balance (``conversion
.unbalanced``), a control line doesn't equal its documents — the refusal is this step's reject,
with C-05's message naming the figures, and the import can't go on until it is corrected (gap
#47). The **lock dates are not moved** here (``lock=False``): finalising the batch does that
(T-01-T49). A session already finalised by this batch is left alone (re-import).
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError

from numo9.conversion.finalise import finalise
from numo9.conversion.services import current_session

from ..dryrun import LoaderReport
from ..models import ImportBatch
from . import common
from .common import reason_of

NAME = "opening_post"
EXPORT_TYPES: tuple[str, ...] = ()
ORDER = 58
EXTERNAL_TYPE = "opening_journal"


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    report = LoaderReport(NAME)
    session = current_session(batch.organisation)
    if session is None:
        return report  # no opening balances in this import
    if session.is_finalised:
        report.add("skip")
        return report
    person = common.person(batch, context)
    try:
        with common.attributed(batch, None, step=NAME):
            done = finalise(session, person, lock=False)
    except ValidationError as error:
        report.reject("", None, reason_of(error))
        return report
    if done.opening_entry is not None:
        common.link(batch, done.opening_entry, EXTERNAL_TYPE, str(session.public_id))
    report.add("create")
    report.totals = {"journal": str(getattr(done.opening_entry, "number", "") or "")}
    return report
