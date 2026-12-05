"""G-08-T03 — TaxProfile: CCPC flag, provinces of permanent establishment with allocation %
(must total 100 %), business-limit share, associated group note."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.corptax.models import CorptaxError, ProvinceAllocation, TaxProfile
from numo9.corptax.profile import allocations_of, profile_of, save_profile
from numo9.tenancy.context import org_context

from .asset_helpers import account, org_with_chart
from .corptax_helpers import profile

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Any:
    return org_with_chart()


def code_of(error: CorptaxError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def test_default_profile_and_home_province(org: Any) -> None:
    found = profile_of(org)
    assert found.pk is None and found.ccpc is True
    assert (found.business_limit_share, found.business_limit_reduction) == (D("100"), D("0"))
    assert allocations_of(org) == [("ON", D("100.00"))]
    prairie = org_with_chart("Prairie Co.", province="SK")
    with org_context(prairie):
        from numo9.orgsettings.service import get_settings

        settings = get_settings(prairie)
        settings.physical_province = "SK"
        settings.save()
    assert allocations_of(prairie) == [("SK", D("100.00"))]


def test_allocation_must_total_100(org: Any) -> None:
    with pytest.raises(CorptaxError) as error:
        profile(org, [("ON", "70"), ("QC", "25")])
    assert code_of(error.value) == "tax.corporate.allocation_total"
    assert "95.00" in error.value.messages[0]
    with org_context(org):
        assert not TaxProfile.objects.exists()  # nothing saved
    saved = profile(org, [("ON", "70"), ("QC", "30")], associated_group_note="Pine Holdings")
    assert allocations_of(org) == [("ON", D("70.00")), ("QC", D("30.00"))]
    assert saved.associated_group_note == "Pine Holdings"


@pytest.mark.parametrize(
    ("pairs", "code"),
    [
        ([("ON", "50"), ("ON", "50")], "tax.corporate.allocation_duplicate"),
        ([("CA", "100")], "tax.corporate.allocation_province"),
        ([("ON", "0"), ("QC", "100")], "tax.corporate.percent_range"),
    ],
)
def test_bad_allocations_refused(org: Any, pairs: list[tuple[str, str]], code: str) -> None:
    with pytest.raises(CorptaxError) as error:
        profile(org, pairs)
    assert code_of(error.value) == code


def test_replacing_allocations_soft_deletes_the_old(org: Any) -> None:
    profile(org, [("ON", "70"), ("QC", "30")])
    profile(org, [("ON", "100")])
    assert allocations_of(org) == [("ON", D("100.00"))]
    with org_context(org):
        gone = ProvinceAllocation.objects.get(province="QC")
        assert gone.deleted_at is not None
        assert TaxProfile.objects.count() == 1


def test_ccpc_share_reduction_and_accounts(org: Any) -> None:
    saved = profile(org, ccpc=False, business_limit_share="40", business_limit_reduction="12.5")
    assert (saved.ccpc, saved.business_limit_share, saved.business_limit_reduction) == (
        False,
        D("40"),
        D("12.5"),
    )
    with pytest.raises(CorptaxError) as error:
        profile(org, business_limit_share="120")
    assert code_of(error.value) == "tax.corporate.percent_range"
    with pytest.raises(CorptaxError) as error:
        save_profile(org, {"expense_account": account(org, "2150")})
    assert code_of(error.value) == "tax.corporate.account_kind"
    save_profile(
        org, {"expense_account": account(org, "7000"), "payable_account": account(org, "2150")}
    )
    expense = profile_of(org).expense_account
    assert expense is not None and expense.code == "7000"


def test_database_rules_and_tenancy(org: Any) -> None:
    saved = profile(org)
    with org_context(org):
        with pytest.raises(IntegrityError), transaction.atomic():
            TaxProfile(organisation=org).save()
        with pytest.raises(IntegrityError), transaction.atomic():
            ProvinceAllocation(
                organisation=org, profile=saved, province="ON", percent=D("101")
            ).save()
    other = org_with_chart("Other Co.")
    with org_context(other):
        assert not TaxProfile.objects.exists()


def test_profile_changes_are_audited(org: Any) -> None:
    from numo9.audit.models import AuditEvent

    profile(org, [("ON", "100")], ccpc=False)
    with org_context(org):
        labels = set(AuditEvent.objects.values_list("object_type", flat=True))
    assert {"corptax.TaxProfile", "corptax.ProvinceAllocation"} <= labels
