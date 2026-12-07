"""T-03-T02 — the training organisation: the U-07 demo seed plus a revision, filed GST/HST
periods, payroll, assets and a loan; resettable (a reset retires the old one and builds anew)."""

from __future__ import annotations

from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db.models import Sum

from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember, OrganisationStatus
from numo9.training.models import TrainingOrganisation
from numo9.training.organisation import (
    build_training_organisation,
    current_training_organisation,
    reset_training_organisation,
)

pytestmark = pytest.mark.django_db


def test_the_training_organisation_has_every_scenario() -> None:
    from numo9.assets.models import FixedAsset
    from numo9.finance.models import Loan
    from numo9.ledger.models import JournalLine
    from numo9.payroll.models import PayRun
    from numo9.sales.models import InvoiceRevision
    from numo9.tax.models import FilingPeriod, PeriodStatus

    result = build_training_organisation(trainer_email="trainer@example.test")
    org = result.organisation
    assert current_training_organisation() == org
    assert not org.is_demo and org.status == OrganisationStatus.ACTIVE
    with org_context(org):
        assert FilingPeriod.objects.filter(status=PeriodStatus.FILED).count() == 2
        revision = InvoiceRevision.objects.order_by("-revision").first()
        assert revision is not None and revision.number_display == "101-1"
        assert set(
            FixedAsset.objects.filter(status="registered").values_list("name", flat=True)
        ) == {"Front-office computers", "Showroom shelving"}
        loan = Loan.objects.get(reference="TRAINING-VL-01")
        assert loan.status == "active"
        run = PayRun.objects.get()
        assert run.status == "approved" and run.lines.count() == 2
        totals = JournalLine._base_manager.filter(organisation=org).aggregate(
            d=Sum("debit"), c=Sum("credit")
        )
    assert totals["d"] == totals["c"] and totals["d"] > Decimal("0")
    assert OrganisationMember.objects.filter(
        organisation=org, user=result.trainer, role="owner"
    ).exists()
    assert result.built["filed_periods"] and result.built["revision"] == "101-1"


def test_reset_retires_the_old_one_and_carries_the_trainers() -> None:
    first = build_training_organisation(trainer_email="trainer@example.test").organisation
    from numo9.accounts.models import User

    helper = User.objects.create_user(email="helper@example.test", password=None, name="Helper")
    OrganisationMember.objects.create(organisation=first, user=helper, role="admin")
    second = reset_training_organisation(trainer_email="trainer@example.test").organisation
    first.refresh_from_db()
    assert second != first and current_training_organisation() == second
    assert first.status == OrganisationStatus.CANCELLED and "(retired " in first.name
    assert not OrganisationMember.objects.filter(organisation=first).exists()
    assert OrganisationMember.objects.filter(organisation=second, user=helper).exists()
    assert TrainingOrganisation._base_manager.filter(retired_at__isnull=True).count() == 1


def test_command_builds_and_refuses_a_second_without_reset() -> None:
    out = StringIO()
    call_command("seed_training_org", "--trainer", "trainer@example.test", stdout=out)
    assert "Training organisation ready" in out.getvalue()
    with pytest.raises(CommandError, match="--reset"):
        call_command("seed_training_org", "--trainer", "trainer@example.test")
    call_command("seed_training_org", "--trainer", "trainer@example.test", "--reset", stdout=out)
    assert TrainingOrganisation._base_manager.count() == 2
