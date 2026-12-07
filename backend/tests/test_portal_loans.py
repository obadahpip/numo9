"""O-05-T08 — loans in the portal [v2.1]: balance, next payment and interest this financial year.
Acceptance: "Figures equal FN-05 report" — every figure is the loan schedule summary's (FN-05-T05)
or the interest report's (FN-05-T04) for the same dates; the runner's schedule summary shows the
same balances."""

from __future__ import annotations

import datetime as dt

import pytest
from freezegun import freeze_time

from numo9.finance.fixtures import load_fixture
from numo9.finance.reports.interest import interest_report
from numo9.finance.reports.schedule_summary import schedule_summary
from numo9.portal.loans import year_start
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.portal_helpers import browser

pytestmark = pytest.mark.django_db
TODAY = dt.date(2027, 3, 31)


@freeze_time("2027-03-31 16:00:00")
def test_figures_equal_the_fn05_reports() -> None:
    org = load_fixture()
    owner = OrganisationMember.objects.get(organisation=org, role="owner").user
    answer = browser(owner).get(f"/api/v1/o/{org.public_id}/portal/loans")
    assert answer.status_code == 200, answer.content
    body = answer.json()
    assert body["as_of"] == "2027-03-31"
    with org_context(org):
        start = year_start(org, TODAY)
        summary = {s.as_dict()["loan"]: s.as_dict() for s in schedule_summary(org, TODAY).loans}
        interest = {
            str(r.loan.public_id): r
            for r in interest_report(org, start, TODAY).rows
            if r.loan is not None
        }
    assert body["year_start"] == start.isoformat()
    assert body["loans"] and {row["id"] for row in body["loans"]} == set(summary)
    for row in body["loans"]:
        report = summary[row["id"]]
        for name in ("balance", "rate", "next_date", "next_payment", "maturity", "currency"):
            assert row[name] == report[name], (row["label"], name)
        found = interest.get(row["id"])
        assert row["interest_ytd"] == (f"{found.accrued:.2f}" if found else "0.00")
    assert any(row["interest_ytd"] != "0.00" for row in body["loans"])
    # The K-01 runner's schedule summary lists the same balances.
    run = browser(owner).get(
        f"/api/v1/o/{org.public_id}/reports/loan-schedule-summary/run", {"as_of": "2027-03-31"}
    )
    assert run.status_code == 200
    shown = str(run.json()["rows"])
    for row in body["loans"]:
        if row["balance"] != "0.00":
            assert row["balance"] in shown


def test_a_role_without_loans_gets_403() -> None:
    from numo9.accounts.models import User

    org = load_fixture()
    clerk = User.objects.create_user("clerk@loans.ca", name="Cal Clerk")
    OrganisationMember.objects.create(organisation=org, user=clerk, role="sales")
    assert browser(clerk).get(f"/api/v1/o/{org.public_id}/portal/loans").status_code == 403
