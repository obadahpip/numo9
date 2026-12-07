"""G-09-T11 — the pre-flight service: return filed? period locked? source ledger balance ≥
amount? approval required? provider healthy? program account valid? → checks with severity.
Acceptance: the fixture shows each warning correctly."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.orgsettings.models import LockDate
from numo9.platform.models import FeatureFlag
from numo9.rbac.models import ApprovalLimit
from numo9.taxpayments.preflight import run
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import chart_org
from tests.taxpayment_helpers import D, obligation
from tests.taxprovider_helpers import route

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = chart_org()
    sara = User.objects.create_user("sara@maple.ca", name="Sara Martin")
    OrganisationMember.objects.create(organisation=org, user=sara, role="accountant_delegate")
    with org_context(org):
        ApprovalLimit.objects.create(
            organisation=org, user=sara, doc_type="tax_payment", max_amount=Decimal("1000.00")
        )
    return {"org": org, "sara": sara, "bank": chequing(org)}


def severities(result: Any) -> dict[str, str]:
    return {key: check.severity for key, check in result.by_key().items()}


def test_all_clear(ctx: dict[str, Any]) -> None:
    obl = obligation(ctx["org"], amount_due=Decimal("800.00"))
    route(ctx["org"], "provider", "stub")
    result = run(obl, user=ctx["sara"], payment_date=D(2026, 10, 20))
    assert severities(result) == {
        "program_account": "ok",
        "amount": "ok",
        "period_locked": "ok",
        "return_filed": "ok",
        "approval": "ok",
        "provider": "ok",
    }
    assert result.can_pay
    assert result.by_key()["program_account"].message == (
        "Program account 123456782 RT 0001 is valid."
    )


def test_each_warning(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    obl = obligation(org, return_filed=False)  # 1,234.56 owing, return not filed
    route(org, "provider", "production")  # the production adapter: flag off → unavailable
    result = run(obl, user=ctx["sara"], source_account=ctx["bank"], payment_date=D(2026, 10, 20))
    checks = result.by_key()
    assert severities(result) == {
        "program_account": "ok",
        "amount": "ok",
        "period_locked": "ok",
        "return_filed": "warning",
        "balance": "warning",
        "approval": "info",
        "provider": "warning",
    }
    assert checks["return_filed"].message == (
        "The GST/HST return for 2026-07-01 – 2026-09-30 isn't marked as filed yet."
    )
    assert "mark it filed first" in checks["return_filed"].help
    assert checks["balance"].message == (
        "RBC Chequing shows $0.00 in your books — less than this payment."
    )
    assert "over your approval limit" in checks["approval"].message
    assert "provider_disabled" in checks["provider"].message
    assert result.can_pay  # warnings never block
    flag = FeatureFlag.objects.create(name="taxpayments.production_provider", everyone=True)
    down = run(obl, user=ctx["sara"]).by_key()["provider"]
    assert (down.severity, down.message) == (
        "warning",
        "The payment provider isn't responding. Nothing was charged.",
    )
    flag.delete()


def test_errors_block(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    obl = obligation(org, program_account="123456782RP0001")  # an RP account for GST/HST
    with org_context(org):
        LockDate(organisation=org, module="tax", level="everyone", date=D(2026, 10, 31)).save()
    result = run(obl, amount=Decimal("2000.00"), payment_date=D(2026, 10, 20))
    checks = result.by_key()
    assert (checks["program_account"].severity, checks["amount"].severity) == ("error", "error")
    assert "RP account" in checks["program_account"].message
    assert checks["amount"].message == "Pay more than 0.00 and at most the balance of $1,234.56."
    assert checks["period_locked"].severity == "error"
    assert "locked to 2026-10-31" in checks["period_locked"].message
    assert not result.can_pay
    nothing = obligation(org, natural_key="k-refund", amount_due=Decimal("-10.00"))
    assert run(nothing).by_key()["amount"].message.startswith("Nothing is owing")


def test_assisted_route_and_no_limit(ctx: dict[str, Any]) -> None:
    org = ctx["org"]
    bob = User.objects.create_user("bob@maple.ca", name="Bob")
    OrganisationMember.objects.create(organisation=org, user=bob, role="admin")
    result = run(obligation(org), user=bob)
    assert result.by_key()["provider"].message.startswith("Assisted route")
    assert "no approval limit" in result.by_key()["approval"].message
