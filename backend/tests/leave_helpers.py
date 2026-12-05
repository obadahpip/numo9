"""Shared helpers for the leave tests (M-03)."""

from __future__ import annotations

from typing import Any

from numo9.leave.models import AccrualMethod, LeavePolicy, LeaveType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def policy(organisation: Organisation, **fields: Any) -> LeavePolicy:
    """A saved leave policy — Ontario vacation following the rule (4 % → 6 % at 5 years) by
    default."""
    values: dict[str, Any] = {
        "name": "Vacation (Ontario)",
        "leave_type": LeaveType.VACATION,
        "accrual_method": AccrualMethod.PER_PERIOD_PCT,
        "jurisdiction": "ON",
        "follows_rule": True,
        **fields,
    }
    with org_context(organisation):
        row = LeavePolicy(organisation=organisation, **values)
        row.save()
        return row


def employee(organisation: Organisation, **fields: Any) -> Any:
    """An active employee (first employment period from the hire date) — people_helpers.worker
    + activate."""
    from numo9.people.lifecycle import activate
    from tests.people_helpers import worker

    row = worker(organisation, **fields)
    with org_context(organisation):
        return activate(row)
