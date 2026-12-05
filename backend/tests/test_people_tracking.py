"""M-02-T07 — departments as the "department" tracking category on journal lines.

Acceptance: payroll lines can carry department tracking. Also: the tracking for a worker follows
their primary position's department on the pay date, none without an assignment, the options list
for filters (archived marked), the report filter counts only the department's lines, and an option
already on journal lines can't change (code and name can).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from numo9.ledger.services import post_journal
from numo9.people.assignments import assign
from numo9.people.tracking import department_tracking, tracking_options
from numo9.reports.aggregation import period_movements
from numo9.reports.parameters import DateRange
from numo9.tenancy.context import org_context
from tests.journal_helpers import pay
from tests.people_helpers import department, position, worker
from tests.report_helpers import report_books

pytestmark = pytest.mark.django_db
D = dt.date


def test_payroll_lines_carry_the_department() -> None:
    books = report_books()
    org = books["org"]
    whs = department(org, "WHS", "Warehouse")
    sal = department(org, "SAL", "Sales", tracking_option="CC-200")
    maya = worker(org)
    with org_context(org):
        assign(maya, position(org, "Picker", whs), None, D(2026, 1, 5))
        assign(maya, position(org, "Rep", sal), None, D(2026, 6, 16))
        assert department_tracking(maya, D(2026, 6, 15)) == {"department": "WHS"}
        assert department_tracking(maya, D(2026, 6, 16)) == {"department": "CC-200"}
        assert department_tracking(maya, D(2025, 1, 1)) == {}
        # Two wage lines as a payroll run would post them (N-05 uses department_tracking).
        for day, amount in ((D(2026, 6, 15), "1000.00"), (D(2026, 6, 30), "1200.00")):
            post_journal(
                pay(
                    books["office"],
                    books["chequing"],
                    amount,
                    day,
                    tracking=department_tracking(maya, day),
                ),
                user=None,
            )
        june = DateRange(D(2026, 6, 1), D(2026, 6, 30))
        office = books["office"].pk
        whs_total = period_movements([june], tracking={"department": ["WHS"]}, accounts=[office])[
            office
        ]
        sal_total = period_movements(
            [june], tracking={"department": ["CC-200"]}, accounts=[office]
        )[office]
        assert whs_total == [Decimal("1000.00")] and sal_total == [Decimal("1200.00")]
        assert [o["value"] for o in tracking_options()] == ["CC-200", "WHS"]
        assert tracking_options()[0]["label"] == "SAL · Sales"

        # The option is used: it can't change; code and name can.
        whs.tracking_option = "CC-900"
        with pytest.raises(ValidationError) as caught:
            whs.full_clean()
        assert caught.value.error_dict["tracking_option"][0].code == (
            "people.department.tracking_in_use"
        )
        whs.tracking_option = "WHS"
        whs.code, whs.name = "WH", "Warehouse & Shipping"
        whs.full_clean()
        whs.save()
        whs.soft_delete()
        assert [o["archived"] for o in tracking_options(include_archived=True)] == [False, True]
