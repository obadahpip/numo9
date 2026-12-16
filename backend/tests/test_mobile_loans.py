"""Y-02-T38 — ``GET /api/v1/mobile/loans``: the loan cards of the mobile app [v2.1].
Acceptance: "Balance equals FN-03 GL liability on fixture" — on the FN-03 tie-out fixture (car loan,
payments 1–4 posted) each card's balance is the loan account's ledger balance (credit − debit) and
the web register's; next payment and maturity are the FN-05 schedule summary's, interest this
financial year the FN-05 interest report's (the portal's figure); the progress share is the
principal repaid. Gated (402 naming Finance) without the product; 403 for a role without loans;
the organisation is the X-Numo9-Org header's (another organisation → 404)."""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from django.test import Client
from freezegun import freeze_time

import numo9.urls  # noqa: F401 — load the URLconf before freeze_time patches date
from numo9.finance.fixtures import load_fixture
from numo9.finance.models import Loan
from numo9.finance.reports.schedule_summary import schedule_summary
from numo9.ledger.balances import balances
from numo9.mobile_home.loans import progress
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, OrganisationMember

pytestmark = pytest.mark.django_db
URL = "/api/v1/mobile/loans"
TODAY = dt.date(2027, 3, 31)


class NoFinance:
    def allows(self, organisation: Any, key: str) -> bool:
        return not key.startswith("finance.")


def _client(org: Any, role: str = "owner") -> tuple[Client, dict[str, str]]:
    from numo9.accounts.models import User

    if role == "owner":
        user = OrganisationMember.objects.get(organisation=org, role="owner").user
    else:
        user = User.objects.create_user(f"{role}-{org.pk}@loans.ca", name="Cal")
        OrganisationMember.objects.create(organisation=org, user=user, role=role)
    client = Client()
    client.force_login(user)
    return client, {"X-Numo9-Org": str(org.public_id)}


@freeze_time("2027-03-31 16:00:00")
def test_cards_equal_the_gl_liability_and_the_fn05_reports() -> None:
    org = load_fixture()
    client, header = _client(org)
    answer = client.get(URL, headers=header)
    assert answer.status_code == 200, answer.content[:500]
    body = answer.json()
    assert body["as_of"] == "2027-03-31" and body["count"] == len(body["loans"]) == 1
    card = body["loans"][0]
    with org_context(org):
        loan = Loan.objects.get(public_id=card["id"])
        net = balances("accounting", accounts=[loan.loan_account_id], organisation=org)[
            loan.loan_account_id
        ]
        report = {s.loan.pk: s for s in schedule_summary(org, TODAY).loans}[loan.pk]
    gl_liability = -net  # a liability: credit − debit
    assert Decimal(card["balance"]) == gl_liability
    assert Decimal("0") < gl_liability < Decimal("35000.00")  # payments 1–4 reduced it
    # the web register shows the same balance
    register = client.get(f"/api/v1/o/{org.public_id}/finance/loans").json()["results"]
    assert {r["id"]: r["balance"] for r in register}[card["id"]] == card["balance"]
    # FN-05 schedule summary and the portal's interest figure
    assert report.next_date is not None and report.maturity is not None
    assert card["next_payment_date"] == report.next_date.isoformat()
    assert card["next_payment"] == f"{report.next_payment:.2f}"
    assert card["maturity"] == report.maturity.isoformat()
    assert card["nominal_annual_rate"] == "6.9900"
    assert card["lender"] == "RBC Royal Bank"
    assert Decimal(card["interest_ytd"]) > 0
    # progress = the principal repaid
    repaid = Decimal(card["principal"]) - gl_liability
    assert card["principal_repaid"] == f"{repaid:.2f}"
    assert Decimal(card["progress"]) == (repaid / Decimal(card["principal"])).quantize(
        Decimal("0.0001")
    )


def test_progress_rules() -> None:
    assert progress(Decimal("1000.00"), Decimal("250.00"), False) == ("750.00", "0.7500")
    assert progress(Decimal("1000.00"), Decimal("1200.00"), False) == ("0.00", "0.0000")
    assert progress(Decimal("1000.00"), Decimal("-5.00"), False) == ("1005.00", "1.0000")
    assert progress(Decimal("1000.00"), Decimal("10.00"), True) == (None, None)
    assert progress(None, Decimal("10.00"), False) == (None, None)
    assert progress(Decimal("0"), Decimal("0"), False) == (None, None)


def test_gated_without_finance(settings: Any) -> None:
    org = load_fixture()
    client, header = _client(org)
    settings.NUMO9_ENTITLEMENT_RESOLVER = "tests.test_mobile_loans.NoFinance"
    gated = client.get(URL, headers=header)
    assert gated.status_code == 402
    assert gated.json()["product"] == "finance"


def test_forbidden_without_the_permission() -> None:
    org = load_fixture()
    clerk, clerk_header = _client(org, "sales")
    assert clerk.get(URL, headers=clerk_header).status_code == 403


def test_another_organisation_is_404() -> None:
    org = load_fixture()
    client, _header = _client(org)
    other = Organisation.objects.create(name="Someone else")
    assert client.get(URL, headers={"X-Numo9-Org": str(other.public_id)}).status_code == 404
    assert client.get(URL).status_code == 404


FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "mobile/src/features/loans/__tests__/fixtures/loan-fixture.json"
)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
VOLATILE = {"created_at", "updated_at", "status_changed_at", "archived_at", "as_of_time"}


def _normalised(bodies: dict[str, Any]) -> dict[str, Any]:
    """Stable ids (in order of appearance) and no timestamps: the fixture the app's tie-out test
    reads (mobile/src/features/loans/__tests__/loanDetail.test.tsx)."""
    ids: dict[str, str] = {}

    def stable(match: re.Match[str]) -> str:
        return ids.setdefault(match.group(0), f"00000000-0000-4000-8000-{len(ids) + 1:012d}")

    def clean(value: Any) -> Any:
        if isinstance(value, dict):
            return {k: clean(v) for k, v in value.items() if k not in VOLATILE}
        if isinstance(value, list):
            return [clean(v) for v in value]
        return UUID.sub(stable, value) if isinstance(value, str) else value

    cleaned: dict[str, Any] = clean(bodies)
    return cleaned


@freeze_time("2027-03-31 16:00:00")
def test_the_app_fixture_is_the_api_answer() -> None:
    """The mobile tie-out fixture is what the API answers on the FN-03 fixture (cards, loan,
    schedule). ``NUMO9_WRITE_MOBILE_FIXTURES=1`` rewrites it after an intended change."""
    org = load_fixture()
    client, header = _client(org)
    cards = client.get(URL, headers=header).json()
    loan_id = cards["loans"][0]["id"]
    base = f"/api/v1/o/{org.public_id}/finance/loans/{loan_id}"
    loan = client.get(base).json()
    schedule = client.get(f"{base}/schedule").json()
    assert schedule["kind"] == "periodic" and len(schedule["lines"]) > 50
    body = _normalised({"cards": cards, "loan": loan, "schedule": schedule})
    text = json.dumps(body, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if os.environ.get("NUMO9_WRITE_MOBILE_FIXTURES") == "1":
        FIXTURE.write_text(text, encoding="utf-8")
    # The data must be the same; the layout is the mobile repo's (Prettier may reflow the file).
    assert json.loads(FIXTURE.read_text(encoding="utf-8")) == json.loads(text)
