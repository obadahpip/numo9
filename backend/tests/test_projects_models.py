"""J-01-T02 — ``Project`` and ``ProjectTask``.

Acceptance: the project code is unique in the organisation (case ignored) — by the model, with a
message naming the project that has it, and by the database; the same code is fine in another
organisation. Also: status, dates, budget and target-margin rules; the customer must be a
customer; tasks with estimate and rate, unique by name in their project; row-level security.
The audit trail is checked through the API (test_projects_api.py).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.projects.models import Project, ProjectsError, ProjectStatus, ProjectTask
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import ordinary_role, raw_count, rls_flags
from tests.project_helpers import customer, project, task

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def codes_of(error: ProjectsError, field: str) -> list[str]:
    return [str(e.code) for e in error.error_dict[field]]


# ---- acceptance: code unique per organisation -------------------------------------------------


def test_code_is_unique_in_the_organisation_case_ignored(org: Organisation) -> None:
    project(org, "RENO-24", "Kitchen renovation")
    with pytest.raises(ProjectsError) as refused:
        project(org, "reno-24", "Bathroom")
    assert codes_of(refused.value, "code") == ["projects.project.code_taken"]
    assert "Kitchen renovation" in str(refused.value)


def test_the_database_refuses_a_duplicate_code(org: Organisation) -> None:
    project(org, "RENO-24")
    with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
        Project.objects.bulk_create([Project(organisation=org, code="Reno-24", name="Copy")])


def test_another_organisation_may_use_the_same_code(org: Organisation) -> None:
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    project(org, "RENO-24")
    assert project(other, "RENO-24").pk


def test_a_deleted_project_frees_its_code(org: Organisation) -> None:
    first = project(org, "TEMP-1")
    with org_context(org):
        first.soft_delete()
    assert project(org, "TEMP-1").pk != first.pk


# ---- field rules ------------------------------------------------------------------------------


@pytest.mark.parametrize("code", ["", "has space", "-lead", "x" * 21, "RENO/24"])
def test_badly_formed_codes_are_refused(org: Organisation, code: str) -> None:
    with pytest.raises(ProjectsError) as refused:
        project(org, code)
    assert codes_of(refused.value, "code") == ["projects.project.code"]


def test_defaults_and_trimmed_values(org: Organisation) -> None:
    made = project(org, "  FIT-07 ", "  Store   fit-out ")
    assert (made.code, made.name, made.status) == ("FIT-07", "Store fit-out", ProjectStatus.ACTIVE)
    assert made.budget_revenue == made.budget_cost == Decimal("0.00")
    assert made.target_margin_pct is None and made.contact is None  # an internal project


def test_dates_budget_and_target_are_checked(org: Organisation) -> None:
    import datetime as dt

    with pytest.raises(ProjectsError) as refused:
        project(
            org,
            start_date=dt.date(2026, 11, 2),
            end_date=dt.date(2026, 11, 1),
            budget_cost=Decimal("-1"),
            target_margin_pct=Decimal("120"),
            name="",
        )
    errors = refused.value.error_dict
    assert set(errors) == {"end_date", "budget_cost", "target_margin_pct", "name"}


def test_database_checks_back_the_rules(org: Organisation) -> None:
    import datetime as dt

    bad: list[dict[str, Any]] = [
        {"status": "done"},
        {"budget_revenue": Decimal("-5")},
        {"start_date": dt.date(2026, 2, 1), "end_date": dt.date(2026, 1, 1)},
        {"target_margin_pct": Decimal("-101")},
        {"code": "a b"},
    ]
    for n, fields in enumerate(bad):
        values = {"code": f"DB-{n}", "name": "Raw", **fields}
        with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
            Project.objects.bulk_create([Project(organisation=org, **values)])


def test_the_customer_must_have_the_customer_role(org: Organisation) -> None:
    from numo9.contacts.models import Contact

    buyer = customer(org)
    assert project(org, contact=buyer).contact == buyer
    with org_context(org):
        supplier = Contact(organisation=org, display_name="Northwood Timber", roles=["supplier"])
        supplier.save()
    with pytest.raises(ProjectsError) as refused:
        project(org, "FIT-07", contact=supplier)
    assert codes_of(refused.value, "contact") == ["projects.project.contact_not_customer"]


def test_completed_and_archived_projects_are_closed_to_costs(org: Organisation) -> None:
    made = project(org)
    assert not made.is_closed_to_costs
    for status, closed in (
        (ProjectStatus.ON_HOLD, False),
        (ProjectStatus.COMPLETED, True),
        (ProjectStatus.ARCHIVED, True),
    ):
        made.status = status
        assert made.is_closed_to_costs is closed


# ---- tasks ------------------------------------------------------------------------------------


def test_tasks_with_estimate_and_rate(org: Organisation) -> None:
    reno = project(org)
    demo = task(reno, "Demolition", estimate_hours=Decimal("16"), rate=Decimal("65"))
    task(reno, "Cabinet install", estimate_hours=Decimal("40"), position=1)
    with org_context(org):
        names = list(reno.tasks.order_by("position").values_list("name", flat=True))
    assert names == ["Demolition", "Cabinet install"]
    assert demo.organisation_id == org.pk and demo.rate == Decimal("65")


def test_task_names_are_unique_in_their_project(org: Organisation) -> None:
    reno = project(org)
    task(reno, "Demolition")
    with pytest.raises(ProjectsError) as refused:
        task(reno, "demolition")
    assert codes_of(refused.value, "name") == ["projects.task.name_taken"]
    assert task(project(org, "FIT-07"), "Demolition").pk  # another project


def test_task_figures_are_not_negative(org: Organisation) -> None:
    reno = project(org)
    with pytest.raises(ProjectsError) as refused:
        task(reno, "", estimate_hours=Decimal("-1"), rate=Decimal("-2"))
    assert set(refused.value.error_dict) == {"name", "estimate_hours", "rate"}
    with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
        ProjectTask.objects.bulk_create(
            [ProjectTask(organisation=org, project=reno, name="Raw", rate=Decimal("-1"))]
        )


# ---- tenancy ------------------------------------------------------------------------


def test_row_level_security_on_both_tables(org: Organisation) -> None:
    assert rls_flags("projects_project") == (True, True)
    assert rls_flags("projects_projecttask") == (True, True)
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    task(project(other, "OTHER-1"), "Theirs")
    task(project(org), "Ours")
    with org_context(org), ordinary_role():
        assert raw_count("projects_project") == 1
        assert raw_count("projects_projecttask") == 1
