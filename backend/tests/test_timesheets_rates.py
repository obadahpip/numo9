"""J-02-T03 — rate resolution: task rate → project rate → the person's default rate; the cost rate
is the person's. Fixture: one person, one project with and without a rate, tasks with and without
one."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.projects.models import ProjectsError
from numo9.tenancy.context import org_context
from numo9.timesheets.models import PersonRate, RateSource, TimeEntryStatus, TimesheetError
from numo9.timesheets.rates import apply_rates, resolve_rate
from tests.project_helpers import project, task
from tests.timesheet_helpers import books, entry

pytestmark = pytest.mark.django_db


def person_rate(ctx: dict[str, Any], who: str, rate: str | None, cost: str | None) -> PersonRate:
    with org_context(ctx["org"]):
        made = PersonRate(
            organisation=ctx["org"],
            user=ctx[who],
            rate=None if rate is None else Decimal(rate),
            cost_rate=None if cost is None else Decimal(cost),
        )
        made.save()
        return made


@pytest.fixture
def ctx() -> dict[str, Any]:
    ctx = books()
    org = ctx["org"]
    ctx["billed"] = project(org, "FIT-07", "Store fit-out", hourly_rate=Decimal("80"))
    ctx["demo"] = task(ctx["billed"], "Demolition", rate=Decimal("95"))
    ctx["free"] = task(ctx["billed"], "Warranty visit", rate=Decimal("0"))
    ctx["visit"] = task(ctx["billed"], "Site visit")
    ctx["admin"] = task(ctx["reno"], "Admin")
    person_rate(ctx, "alex", "70", "38.50")
    return ctx


@pytest.mark.parametrize(
    ("project_key", "task_key", "who", "rate", "source", "cost"),
    [
        ("billed", "demo", "alex", "95", RateSource.TASK, "38.50"),
        ("billed", "free", "alex", "0", RateSource.TASK, "38.50"),
        ("billed", "visit", "alex", "80", RateSource.PROJECT, "38.50"),
        ("billed", None, "alex", "80", RateSource.PROJECT, "38.50"),
        ("reno", "admin", "alex", "70", RateSource.PERSON, "38.50"),
        ("reno", None, "alex", "70", RateSource.PERSON, "38.50"),
        ("reno", None, "jo", None, RateSource.NONE, None),
        ("billed", "visit", "jo", "80", RateSource.PROJECT, None),
    ],
)
def test_fixture_resolves_the_right_rate(
    ctx: dict[str, Any],
    project_key: str,
    task_key: str | None,
    who: str,
    rate: str | None,
    source: str,
    cost: str | None,
) -> None:
    resolved = resolve_rate(ctx[project_key], ctx[task_key] if task_key else None, ctx[who])
    assert resolved.rate == (None if rate is None else Decimal(rate))
    assert resolved.source == source
    assert resolved.cost_rate == (None if cost is None else Decimal(cost))


def test_apply_rates_on_a_draft_and_not_once_submitted(ctx: dict[str, Any]) -> None:
    made = entry(ctx["alex"], ctx["billed"], task=ctx["demo"])
    apply_rates(made)
    assert (made.rate, made.cost_rate, made.rate_source) == (
        Decimal("95"),
        Decimal("38.50"),
        RateSource.TASK,
    )
    with org_context(ctx["org"]):
        made.save()
        made.status = TimeEntryStatus.SUBMITTED
        ctx["demo"].rate = Decimal("120")
        ctx["demo"].save()
    apply_rates(made)
    assert made.rate == Decimal("95")  # kept from the draft


def test_a_deleted_person_rate_no_longer_applies(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        PersonRate.objects.get(user=ctx["alex"]).soft_delete()
    assert resolve_rate(ctx["reno"], None, ctx["alex"]).source == RateSource.NONE


def test_rates_are_never_negative(ctx: dict[str, Any]) -> None:
    with pytest.raises(TimesheetError):
        person_rate(ctx, "jo", "-1", None)
    with org_context(ctx["org"]):
        ctx["reno"].hourly_rate = Decimal("-5")
        with pytest.raises(ProjectsError):
            ctx["reno"].save()
