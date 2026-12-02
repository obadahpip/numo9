"""I-01-T08: the register's start date is the conversion date — no blocking setup step."""

from __future__ import annotations

import datetime as dt

import pytest

from numo9.assets.start import bought_before_start, register_start, register_state
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .asset_helpers import fixed_asset, org_with_chart

pytestmark = pytest.mark.django_db


def _set_year_end(org: Organisation, month: int, day: int) -> None:
    from numo9.orgsettings.service import get_settings

    with org_context(org):
        settings = get_settings(org)
        settings.fye_month, settings.fye_day = month, day
        settings.save()


def test_new_organisation_opens_without_setup_from_its_fiscal_year_start() -> None:
    org = org_with_chart()
    _set_year_end(org, 12, 31)
    start = register_start(org)
    created = org.created_at.date()
    assert start.source == "fiscal_year"
    assert (start.date.month, start.date.day) == (1, 1)
    assert start.date <= created + dt.timedelta(days=1)
    state = register_state(org)
    assert state["setup_required"] is False
    assert state["start_source"] == "fiscal_year"
    assert state["start_date"] == start.date.isoformat()


def test_fiscal_year_start_follows_the_year_end() -> None:
    org = org_with_chart()
    _set_year_end(org, 3, 31)
    start = register_start(org)
    assert start.source == "fiscal_year"
    assert (start.date.month, start.date.day) == (4, 1)
    assert start.date <= org.created_at.date()


def test_conversion_date_is_the_default_start_date() -> None:
    from numo9.conversion.services import start_conversion, update_session

    org = org_with_chart()
    session = start_conversion(org, dt.date(2026, 4, 1), user=None)
    start = register_start(org)
    assert (start.date, start.source) == (dt.date(2026, 4, 1), "conversion")
    assert register_state(org) == {
        "start_date": "2026-04-01",
        "start_source": "conversion",
        "setup_required": False,
    }
    # Nothing is stored: moving the conversion date moves the register's start with it.
    with org_context(org):
        update_session(session, conversion_date=dt.date(2026, 1, 1))
    assert register_start(org).date == dt.date(2026, 1, 1)


def test_assets_bought_before_the_start_date_bring_opening_amortization() -> None:
    from numo9.conversion.services import start_conversion

    org = org_with_chart()
    start_conversion(org, dt.date(2026, 4, 1), user=None)
    start = register_start(org)
    old = fixed_asset(org, purchase_date=dt.date(2024, 5, 1), in_service_date=dt.date(2024, 5, 1))
    new = fixed_asset(org, purchase_date=dt.date(2026, 6, 1), in_service_date=dt.date(2026, 6, 1))
    undated = fixed_asset(org, purchase_date=None, in_service_date=None)
    assert bought_before_start(old, start) is True
    assert bought_before_start(new, start) is False
    assert bought_before_start(undated, start.date) is False
