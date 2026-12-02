"""K-04-T02 — Budget (name, fiscal year, version, book, status) + BudgetLine (account,
project/tracking, period, amount).

Acceptance: unique (budget, account, dimension, period) — a second line for the same cell is
refused by the database, also when the project (the dimension) is empty. Also: fiscal-year dates
from the organisation's year end, one approved budget per year / book / version, names unique,
lines only on revenue / expense accounts in the budget's months and only while it is a draft,
tenant scoping and row-level security, audit of budget changes.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.budgets.models import Budget, BudgetError, BudgetLine, BudgetStatus, month_starts
from numo9.orgsettings.service import get_settings
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.budget_helpers import budget, chart, line
from tests.item_helpers import ordinary_role, raw_count, rls_flags
from tests.project_helpers import project

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def test_defaults_and_fiscal_year_dates(org: Organisation) -> None:
    made = budget(org)
    assert (made.version, made.book, made.status) == ("original", "accounting", "draft")
    assert (made.start_date, made.end_date) == (dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    assert len(made.months) == 12 and made.months[0] == dt.date(2026, 1, 1)


def test_fiscal_year_is_numbered_by_the_year_it_ends(org: Organisation) -> None:
    with org_context(org):
        settings = get_settings(org)
        settings.fye_month, settings.fye_day = 3, 31
        settings.save()
    made = budget(org, fiscal_year=2026)
    assert (made.start_date, made.end_date) == (dt.date(2025, 4, 1), dt.date(2026, 3, 31))
    assert made.months[0] == dt.date(2025, 4, 1) and made.months[-1] == dt.date(2026, 3, 1)


def test_month_starts_covers_a_mid_month_year_end() -> None:
    months = month_starts(dt.date(2025, 6, 16), dt.date(2026, 6, 15))
    assert len(months) == 13 and months[0] == dt.date(2025, 6, 1)


def test_unique_cell_including_an_empty_project(org: Organisation) -> None:
    accounts = chart(org)
    reno = project(org)
    made = budget(org)
    line(made, accounts["sales"], 1, "1000")
    line(made, accounts["sales"], 1, "400", project=reno)  # another dimension: allowed
    line(made, accounts["sales"], 2, "1000")  # another month: allowed
    with org_context(org):
        for dimension in (None, reno):
            with pytest.raises(IntegrityError), transaction.atomic():
                BudgetLine(
                    organisation=org,
                    budget=made,
                    account=accounts["sales"],
                    project=dimension,
                    period=dt.date(2026, 1, 1),
                    amount=Decimal("5"),
                ).save()
        assert BudgetLine.objects.filter(budget=made).count() == 3


def test_the_same_cell_in_another_budget_is_allowed(org: Organisation) -> None:
    accounts = chart(org)
    line(budget(org, "A"), accounts["rent"], 1, "2500")
    line(budget(org, "B", version="revised"), accounts["rent"], 1, "2600")
    with org_context(org):
        assert BudgetLine.objects.count() == 2


def test_period_must_be_a_month_start_of_the_budget(org: Organisation) -> None:
    accounts = chart(org)
    made = budget(org)
    with pytest.raises(BudgetError) as refused:
        line(made, accounts["rent"], 1, "10", year=2027)
    assert refused.value.error_dict["period"][0].code == "budgets.line.period"
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        BudgetLine.objects.bulk_create(
            [
                BudgetLine(
                    organisation=org,
                    budget=made,
                    account=accounts["rent"],
                    period=dt.date(2026, 1, 15),
                    amount=Decimal("1"),
                )
            ]
        )


def test_lines_plan_revenue_and_expense_accounts_only(org: Organisation) -> None:
    accounts = chart(org)
    with pytest.raises(BudgetError) as refused:
        line(budget(org), accounts["bank"], 1, "10")
    assert refused.value.error_dict["account"][0].code == "budgets.line.account_type"


def test_lines_change_only_while_draft(org: Organisation) -> None:
    accounts = chart(org)
    made = budget(org)
    line(made, accounts["rent"], 1, "2500")
    with org_context(org):
        made.status = BudgetStatus.APPROVED
        made.save()
    with pytest.raises(BudgetError) as refused:
        line(made, accounts["rent"], 2, "2500")
    assert refused.value.error_dict["budget"][0].code == "budgets.budget.locked"


def test_names_are_unique_case_ignored(org: Organisation) -> None:
    budget(org, "FY2026 operating")
    with pytest.raises(BudgetError) as refused:
        budget(org, "fy2026 OPERATING")
    assert refused.value.error_dict["name"][0].code == "budgets.budget.name_taken"
    with pytest.raises(BudgetError):
        budget(org, "   ")


def test_one_approved_budget_per_year_book_and_version(org: Organisation) -> None:
    budget(org, "Original", status="approved")
    budget(org, "Revised", version="revised", status="approved")  # another version
    budget(org, "Tax plan", book="tax", status="approved")  # another book
    budget(org, "FY2027", fiscal_year=2027, status="approved")  # another year
    with pytest.raises(BudgetError) as refused:
        budget(org, "Second original", status="approved")
    assert refused.value.error_dict["status"][0].code == "budgets.budget.approved_taken"
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        Budget.objects.bulk_create(
            [
                Budget(
                    organisation=org,
                    name="Raw",
                    fiscal_year=2026,
                    status="approved",
                    start_date=dt.date(2026, 1, 1),
                    end_date=dt.date(2026, 12, 31),
                )
            ]
        )


def test_database_checks_refuse_unknown_values(org: Organisation) -> None:
    made = budget(org)
    for column, value in (("book", "both"), ("status", "open"), ("version", "v3")):
        with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                f"UPDATE budgets_budget SET {column} = %s WHERE id = %s",  # noqa: S608
                [value, made.pk],
            )


def test_tenant_scoping_and_row_level_security(org: Organisation) -> None:
    assert rls_flags("budgets_budget") == (True, True)
    assert rls_flags("budgets_budgetline") == (True, True)
    other = Organisation.objects.create(name="Northern Lights Ltd.")
    line(budget(other, "Theirs"), chart(other)["rent"], 1, "1")
    ours = budget(org, "Ours")
    line(ours, chart(org)["rent"], 1, "1")
    with org_context(org):
        assert list(Budget.objects.values_list("name", flat=True)) == ["Ours"]
    with org_context(org), ordinary_role():
        assert raw_count("budgets_budget") == 1
        assert raw_count("budgets_budgetline") == 1


def test_budget_changes_are_audited(org: Organisation) -> None:
    made = budget(org)
    with org_context(org):
        made.name = "FY2026 operating (board)"
        made.save()
        events = AuditEvent.objects.filter(
            object_type="budgets.Budget", object_id=str(made.public_id)
        )
        assert events.count() >= 2
