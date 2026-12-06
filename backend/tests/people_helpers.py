"""Shared helpers for the people (HR) tests (M-01, M-02).

Test SINs: never real numbers. ``046 454 286`` is the CRA's published test SIN; the others are
made-up numbers that pass the check digit (Luhn) — ``make_sin()`` builds more from a seed.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.orgsettings.validators import luhn_valid
from numo9.people.models import Worker
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

#: CRA test SIN (passes Luhn) and other Luhn-valid made-up numbers for fixtures.
SIN_A = "046454286"
SIN_B = "130692544"
SIN_C = "193456787"
#: A temporary SIN (starts with 9) that passes Luhn.
SIN_TEMP = "912345675"


def make_sin(seed: int, first: str = "1") -> str:
    """A made-up 9-digit SIN passing Luhn: ``first`` + 7 digits from ``seed`` + check digit."""
    body = f"{first}{seed % 10_000_000:07d}"
    for check in "0123456789":
        if luhn_valid(body + check):
            return body + check
    raise AssertionError("unreachable")


def worker(organisation: Organisation, **fields: Any) -> Worker:
    """A saved worker after ``full_clean`` (Ontario employee hired 5 Jan 2026 by default)."""
    values: dict[str, Any] = {
        "legal_first_name": "Maya",
        "legal_last_name": "Chen",
        "email": "maya.chen@mapleandpine.ca",
        "province_of_employment": "ON",
        "hire_date": dt.date(2026, 1, 5),
    }
    values.update(fields)
    with org_context(organisation):
        row = Worker(organisation=organisation, **values)
        row.full_clean()
        row.save()
        return row


def link_user(row: Worker, user: Any) -> Any:
    """Link ``row`` to ``user`` for self-service (M-06-T02: the explicit worker ↔ user link that
    leave routing, the timesheet import and policy notifications read)."""
    from numo9.people.worker_users import link

    return link(row, user)


def link_matching(organisation: Organisation, workers: Any, users: Any) -> None:
    """Fixture shortcut: link each worker to the user whose sign-in email is the worker's email —
    explicitly, as HR would (M-06-T02; nothing links by email at run time any more)."""
    by_email = {u.email.lower(): u for u in users}
    with org_context(organisation):
        for row in workers:
            user = by_email.get((row.email or "").lower())
            if user is not None:
                link_user(row, user)


def department(organisation: Organisation, code: str, name: str = "", **fields: Any) -> Any:
    """A saved department after ``full_clean`` (M-02)."""
    from numo9.people.models import Department

    with org_context(organisation):
        row = Department(organisation=organisation, code=code, name=name or code, **fields)
        row.full_clean()
        row.save()
        return row


def position(organisation: Organisation, title: str, dept: Any, **fields: Any) -> Any:
    """A saved position after ``full_clean`` (M-02)."""
    from numo9.people.models import Position

    with org_context(organisation):
        row = Position(organisation=organisation, title=title, department=dept, **fields)
        row.full_clean()
        row.save()
        return row
