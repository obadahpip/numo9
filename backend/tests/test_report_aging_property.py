"""K-03-T09 — property test (Hypothesis): any sequence of invoice approvals, revisions (up and
down, below what is paid), payments received, customer credits applied and refunded, and credit
notes applied — and no direct journal to the control account — keeps

    **AR aging total = AR control balance**

after **every** step: the customer's aging total (the K-03 open items through the aging engine,
the figure the aged receivables report prints) equals the customer's balance on the AR control
account, and the AR control reconciliation (K-03-T05) shows no difference for the organisation
(checked every 25 sequences: the whole organisation's open items grow with the run). The aging
buckets only split the total, so the report's total is checked too, in the default and a custom
set of buckets.

The steps are the D-03b-T13 property test's own (``tests.test_invoice_revision_property``: real
posting services, one fresh customer per sequence). Acceptance: 1,000 sequences. Each takes about
a second, so a routine run does 40 and ``NUMO9_AGING_PROPERTY_EXAMPLES=1000`` runs the acceptance
count (the release / nightly setting, as the other ledger property tests).
"""

from __future__ import annotations

import contextlib
import datetime as dt
import os
from decimal import Decimal
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from hypothesis import HealthCheck, given, settings

from numo9.ledger.models import LedgerError
from numo9.reports.aging import age_side, buckets_from
from numo9.reports.control import reconcile_control
from numo9.reports.open_items import open_items
from numo9.sales.ledger_check import ar_control
from numo9.tenancy.context import org_context
from tests.test_invoice_revision_property import books as books  # noqa: F401  (the fixture)
from tests.test_invoice_revision_property import customer, step, steps

pytestmark = pytest.mark.django_db
ZERO = Decimal("0.00")
SEQUENCES = int(os.environ.get("NUMO9_AGING_PROPERTY_EXAMPLES", "40"))
#: Past every date a step posts on (revisions reverse on the day they are made).
AS_AT = dt.date(2099, 12, 31)


def assert_aging_equals_control(books: dict[str, Any], who: Any) -> None:
    org = books["org"]
    with org_context(org):
        items = open_items(org, "receivables", AS_AT, contacts=[who.pk])
        aging = age_side(org, "receivables", AS_AT, contacts=[who.pk])
        custom = age_side(org, "receivables", AS_AT, contacts=[who.pk], edges=(7, 45))
    ledger = ar_control(org, who).get(who.pk)
    control = ledger.ledger if ledger is not None else ZERO
    total = sum((item.outstanding for item in items), ZERO)
    assert total == control, f"aging {total} ≠ AR control {control}"
    assert aging.total == total == custom.total
    assert len(custom.buckets) == len(buckets_from((7, 45)))


@settings(
    max_examples=SEQUENCES,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(ops=steps)
def test_aging_total_equals_ar_control(books: dict[str, Any], ops: list[tuple[Any, ...]]) -> None:  # noqa: F811
    who = customer(books)
    invoices: list[Any] = []
    for op in ops:
        # A refused step (over-allocation…) changes nothing (D-03b-T13).
        with contextlib.suppress(LedgerError, ValidationError):
            step(books, who, invoices, op)
        assert_aging_equals_control(books, who)
    if books["count"] % 25 == 1:  # and the whole organisation, every 25 sequences
        with org_context(books["org"]):
            found = reconcile_control(books["org"], "receivables", AS_AT)
        assert found.difference == ZERO and found.offending == []
