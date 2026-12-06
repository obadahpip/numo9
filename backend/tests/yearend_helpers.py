"""Shared fixtures for the year-end slip tests (N-08): an Ontario employer, workers, slip years."""

from __future__ import annotations

from typing import Any

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.yearend.models import Slip, SlipYear
from tests.hrdocs_helpers import employer

__all__ = ["employer", "slip", "slip_year"]


def slip_year(org: Organisation, tax_year: int = 2026, **fields: Any) -> SlipYear:
    with org_context(org):
        row = SlipYear(organisation=org, tax_year=tax_year, **fields)
        row.clean()
        row.save()
        return row


def slip(year: SlipYear, **fields: Any) -> Slip:
    with org_context(year.organisation):
        row = Slip(organisation=year.organisation, slip_year=year, **fields)
        row.save()
        return row
