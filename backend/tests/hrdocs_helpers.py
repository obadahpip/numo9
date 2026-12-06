"""Shared fixtures for the HR documents tests (M-05): an Ontario employer with settings, an
employee with a primary position and a manager."""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.orgsettings.service import get_settings
from numo9.people.assignments import assign
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import department, position, worker

D = dt.date


def employer(name: str = "Maple & Pine Supply Co.") -> Organisation:
    org = Organisation.objects.create(name=name)
    with org_context(org):
        settings = get_settings(org)
        settings.legal_name = "Maple & Pine Supply Co. Ltd."
        settings.mailing_line1 = "200 Bay St"
        settings.mailing_line2 = "Suite 1200"
        settings.mailing_city = "Toronto"
        settings.mailing_province = "ON"
        settings.mailing_postal_code = "M5J 2J5"
        settings.phone = "416-555-0100"
        settings.email = "hr@mapleandpine.ca"
        settings.save()
    return org


def staff(org: Organisation, *, with_position: bool = True, **fields: Any) -> dict[str, Any]:
    """Maya Chen (Warehouse Lead, Operations) reporting to Omar Haddad (Operations Manager)."""
    values: dict[str, Any] = {
        "address_line1": "88 Queen St W",
        "city": "Toronto",
        "province": "ON",
        "postal_code": "M5H 2N2",
        **fields,
    }
    maya = worker(org, **values)
    omar = worker(org, legal_first_name="Omar", legal_last_name="Haddad", email="omar@mp.ca")
    out: dict[str, Any] = {"worker": maya, "manager": omar}
    if with_position:
        ops = department(org, "OPS", "Operations")
        lead = position(org, "Warehouse Lead", ops)
        boss = position(org, "Operations Manager", ops)
        with org_context(org):
            assign(omar, boss, None, D(2026, 1, 5))
            assign(maya, lead, omar, D(2026, 1, 5))
        out.update(department=ops, position=lead)
    return out
