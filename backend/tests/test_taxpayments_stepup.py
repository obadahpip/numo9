"""G-09-T14 — step-up 2FA for payments ≥ a configurable threshold (default $10,000).
Acceptance: without a TOTP code → 403 step_up_required (the API exception, rendered by DRF)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from allauth.mfa.totp.internal.auth import (
    TOTP,
    format_hotp_value,
    generate_totp_secret,
    hotp_value,
    yield_hotp_counters_from_time,
)
from django.test import override_settings
from rest_framework.views import exception_handler

from numo9.accounts.models import User
from numo9.taxpayments.stepup import StepUpRequired, needs_step_up, require_step_up

pytestmark = pytest.mark.django_db


def current_code(secret: str) -> str:
    counters = list(yield_hotp_counters_from_time())
    return str(format_hotp_value(hotp_value(secret, counters[len(counters) // 2])))


@pytest.fixture
def owner() -> tuple[User, str]:
    user = User.objects.create_user("omar@maple.ca", name="Omar")
    secret = generate_totp_secret()
    TOTP.activate(user, secret)
    return user, secret


def test_without_totp_403_step_up_required(owner: tuple[User, str]) -> None:
    user, _secret = owner
    with pytest.raises(StepUpRequired) as error:
        require_step_up(user, Decimal("10000.00"), None)
    response = exception_handler(error.value, {})
    assert response is not None
    assert response.status_code == 403
    assert error.value.get_codes() == "step_up_required"
    with pytest.raises(StepUpRequired):
        require_step_up(user, Decimal("12000.00"), "000000")


def test_fresh_code_passes_once_and_below_threshold_nothing_asked(owner: tuple[User, str]) -> None:
    user, secret = owner
    code = current_code(secret)
    require_step_up(user, Decimal("10000.00"), code)
    with pytest.raises(StepUpRequired):  # the same code again: used
        require_step_up(user, Decimal("10000.00"), code)
    require_step_up(user, Decimal("9999.99"), None)
    assert not needs_step_up(Decimal("9999.99")) and needs_step_up(Decimal("10000.00"))


def test_no_authenticator_says_set_one_up_and_threshold_is_configurable() -> None:
    user = User.objects.create_user("sara@maple.ca", name="Sara")
    with pytest.raises(StepUpRequired) as error:
        require_step_up(user, Decimal("50000.00"), "123456")
    assert "set up an authenticator app" in str(error.value.detail)
    with override_settings(NUMO9_TAXPAY_STEP_UP_THRESHOLD="500.00"):
        assert needs_step_up(Decimal("500.00"))
        with pytest.raises(StepUpRequired):
            require_step_up(user, Decimal("600.00"), None)


def test_request_payment_asks_for_the_code(owner: tuple[User, str]) -> None:
    from numo9.rbac.models import ApprovalLimit
    from numo9.taxpayments.approvals import request_payment
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation, OrganisationMember
    from tests.taxpayment_helpers import obligation

    user, secret = owner
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    OrganisationMember.objects.create(organisation=org, user=user, role="owner")
    with org_context(org):
        ApprovalLimit.objects.create(
            organisation=org, user=user, doc_type="tax_payment", max_amount=Decimal("50000")
        )
    big = obligation(org, amount_due=Decimal("12000.00"))
    with pytest.raises(StepUpRequired):
        request_payment(big, user)
    started = request_payment(big, user, totp_code=current_code(secret))
    assert (started.created, started.payment.status) == (True, "initiated")
