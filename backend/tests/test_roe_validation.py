"""N-09-T05 — validation rules per block.

Acceptance: incomplete → errors listed. A complete ROE (fixture filled by hand, as the auto-fill
will) is valid; each incomplete or inconsistent block produces its coded error on that block
(employer address / RP account, SIN and address, dates, 15A / 15B / 15C against the pay-period
lookback data, reason contact, K00 comment, 17A / 17B / 17C / 19 lines and limits, amended ROE);
checks (occupation, first day before hire, periods before the first day) never block;
``require_valid`` raises ``roe.incomplete`` listing the errors; the report's per-block statuses
and sections.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.orgsettings.models import OrganisationSettings, TaxRegistration
from numo9.people import pii
from numo9.roe.models import ROE, RoeError, ROEPayPeriodEarning
from numo9.roe.validation import BLOCKS, SECTIONS, limits, require_valid, validate
from numo9.tenancy.context import org_context
from tests.roe_helpers import add_payment, make_roe, roe_org, roe_worker

pytestmark = pytest.mark.django_db

D = dt.date


def codes_by_block(roe: ROE) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for issue in validate(roe).issues:
        out.setdefault(issue.block, []).append(issue.code)
    return out


def test_complete_roe_is_valid() -> None:
    org = roe_org()
    roe = make_roe(org)
    report = validate(roe)
    assert report.issues == []
    assert report.valid
    body = report.as_dict()
    assert body["valid"] and body["errors"] == 0 and body["warnings"] == 0
    assert set(body["blocks"]) == set(BLOCKS)
    assert {b["status"] for b in body["blocks"].values()} == {"ok"}
    assert [s["key"] for s in body["sections"]] == [key for key, _blocks in SECTIONS]


def test_incomplete_roe_lists_errors_per_block() -> None:
    """Acceptance: an incomplete ROE lists every error, each on its block."""
    org = roe_org(rp=False)
    OrganisationSettings._base_manager.filter(organisation=org).update(
        mailing_line1="", mailing_city="", mailing_postal_code=""
    )
    bare = roe_worker(org, address_line1="", postal_code="")
    with org_context(org):
        pii.set_sin(bare, "")
        bare.save()
    roe = make_roe(
        org,
        worker=bare,
        periods=None,
        insurable_hours=None,
        insurable_earnings=None,
        occupation="",
        contact_name="",
        contact_phone="555",
        reason_code="K00",
    )
    found = codes_by_block(roe)
    assert found["4"] == ["roe.v.employer_address"] * 3  # street, city, province
    assert found["5"] == ["roe.v.no_rp_account"]
    assert found["7"] == ["roe.v.employer_postal_code"]
    assert found["8"] == ["roe.v.no_sin"]
    assert found["9"] == ["roe.v.employee_identity", "roe.v.employee_identity"]
    assert found["13"] == ["roe.v.no_occupation"]
    assert found["15A"] == ["roe.v.required"]
    assert found["15B"] == ["roe.v.required"]
    assert found["15C"] == ["roe.v.no_final_period"]
    assert found["16"] == ["roe.v.contact", "roe.v.contact_phone"]
    assert found["18"] == ["roe.v.comment_required"]
    report = validate(roe)
    assert not report.valid
    assert len(report.errors) == 14 and len(report.warnings) == 1
    body = report.as_dict()
    assert body["blocks"]["13"]["status"] == "warning"
    assert body["blocks"]["5"]["status"] == "error"
    assert body["blocks"]["10"]["status"] == "ok"
    assert {s["key"]: s["status"] for s in body["sections"]}["final_pay"] == "ok"
    message = body["blocks"]["5"]["issues"][0]["message"]
    assert "Settings → Tax registrations" in message

    with pytest.raises(RoeError) as caught:
        require_valid(roe)
    error = caught.value.error_dict["__all__"][0]
    assert error.code == "roe.incomplete"
    assert "fix 14 problem(s)" in str(error.message)
    assert "15C: Enter the insurable earnings of pay period 1" in str(error.message)


def test_physical_address_used_when_no_mailing_address() -> None:
    org = roe_org()
    OrganisationSettings._base_manager.filter(organisation=org).update(
        mailing_line1="",
        physical_line1="9 Front St",
        physical_city="Toronto",
        physical_province="ON",
        physical_postal_code="M5J 2N1",
    )
    assert validate(make_roe(org)).valid


def test_inactive_rp_account_and_bad_postal_code() -> None:
    org = roe_org()
    TaxRegistration._base_manager.filter(organisation=org).update(effective_to=D(2026, 6, 30))
    OrganisationSettings._base_manager.filter(organisation=org).update(mailing_postal_code="12345")
    found = codes_by_block(make_roe(org))
    assert found["5"] == ["roe.v.no_rp_account"]
    assert found["7"] == ["roe.v.employer_postal_code"]


def test_dates_rules() -> None:
    org = roe_org()
    late = make_roe(org, final_pay_period_end=D(2026, 11, 27))  # 14 days after block 11
    assert codes_by_block(late)["12"] == ["roe.v.final_period_too_late"]
    early = make_roe(org, worker=roe_worker(org, hire_date=D(2026, 6, 1)))
    assert codes_by_block(early)["10"] == ["roe.v.before_hire"]
    assert validate(early).valid  # a check, not an error


def test_first_day_must_follow_previous_submitted_roe() -> None:
    org = roe_org()
    first = make_roe(org)
    with org_context(org):
        first.transition("ready")
        first.save()
        first.serial_number = "W12345678"
        first.transition("submitted")
        first.save()
    second = make_roe(
        org,
        worker=first.worker,
        first_day_worked=D(2026, 11, 13),
        last_day_paid=D(2027, 3, 12),
        final_pay_period_end=D(2027, 3, 19),
        periods=9,
    )
    found = codes_by_block(second)
    assert found["10"] == ["roe.v.overlaps_previous"]
    assert "W12345678" in validate(second).errors[0].message
    with org_context(org):
        ROE.objects.filter(pk=second.pk).update(first_day_worked=D(2026, 11, 16))
    second.refresh_from_db()
    assert "10" not in codes_by_block(second)


def test_recall_date_after_last_day_paid() -> None:
    org = roe_org()
    roe = make_roe(org, recall_code="Y", recall_date=D(2026, 11, 10))
    assert codes_by_block(roe)["14"] == ["roe.v.recall_date"]
    assert validate(make_roe(org, recall_code="Y", recall_date=D(2027, 3, 1))).valid


def test_15b_must_match_the_lookback_sum() -> None:
    org = roe_org()
    roe = make_roe(org, insurable_earnings=Decimal("30000.00"))
    issues = [i for i in validate(roe).issues if i.block == "15B"]
    assert [i.code for i in issues] == ["roe.v.total_mismatch"]
    assert "last 14 pay periods" in issues[0].message and "28000.00" in issues[0].message
    # Weekly: 15B counts 27 periods.
    weekly = make_roe(
        org,
        pay_period_type="W",
        last_day_paid=D(2026, 11, 20),
        periods=30,
        first_day_worked=D(2026, 4, 20),
        insurable_earnings=Decimal("54000.00"),
    )
    assert "15B" not in codes_by_block(weekly)


def test_15c_gaps_counts_and_zero_periods() -> None:
    org = roe_org()
    roe = make_roe(org, periods=15)
    with org_context(org):
        ROEPayPeriodEarning.objects.filter(roe=roe, period_number__in=[4, 5]).delete()
    assert codes_by_block(roe)["15C"] == ["roe.v.gap"]
    assert "Pay periods 4, 5 are missing" in validate(roe).errors[0].message

    # Zero-earning periods are fine (reported as 0.00).
    zero = make_roe(org, insurable_earnings=Decimal("26000.00"))
    with org_context(org):
        ROEPayPeriodEarning.objects.filter(roe=zero, period_number=3).update(amount=0)
    assert validate(zero).valid

    # A worker employed since January needs every bi-weekly period up to 27.
    long = make_roe(org, first_day_worked=D(2026, 1, 5), periods=14)
    issue = next(i for i in validate(long).issues if i.block == "15C")
    assert issue.code == "roe.v.missing_periods"
    assert "has 14 pay periods but at least 22 are needed" in issue.message

    too_many = make_roe(org, first_day_worked=D(2025, 1, 6), periods=28)
    assert "roe.v.too_many_periods" in codes_by_block(too_many)["15C"]

    before = make_roe(org, first_day_worked=D(2026, 9, 1), periods=14)
    assert codes_by_block(before)["15C"] == ["roe.v.periods_before_first_day"]
    assert validate(before).valid


def test_hours_needed_with_earnings() -> None:
    org = roe_org()
    roe = make_roe(org, insurable_hours=Decimal("0"))
    assert codes_by_block(roe)["15A"] == ["roe.v.hours_without_earnings"]


def test_comment_length_from_data() -> None:
    org = roe_org()
    roe = make_roe(org, comments="x" * (limits()["comment_max_length"] + 1))
    assert codes_by_block(roe)["18"] == ["roe.v.too_long"]
    assert validate(make_roe(org, reason_code="K00", comments="Change of owner")).valid


def test_payment_blocks() -> None:
    org = roe_org()
    roe = make_roe(org)
    add_payment(roe, "17A", "1200.00", code="3")  # code 3 needs dates
    add_payment(roe, "17B", "160.00", start_date=D(2026, 11, 11))  # before last day paid
    add_payment(roe, "17B", "160.00", start_date=D(2026, 12, 25))
    for _ in range(4):
        add_payment(roe, "17C", "500.00", code="E00")
    add_payment(roe, "19", "300.00", code="PSL01", period="week")  # no start date
    found = codes_by_block(roe)
    assert found["17A"] == ["roe.v.vacation_dates"]
    assert found["17B"] == ["roe.v.holiday_date"]
    assert found["17C"] == ["roe.v.too_many_lines"]
    assert found["19"] == ["roe.v.special_date"]

    clean = make_roe(org)
    add_payment(clean, "17A", "800.00", code="2")
    add_payment(clean, "17B", "160.00", start_date=D(2026, 12, 25))
    add_payment(clean, "17C", "4000.00", code="Y00")
    add_payment(clean, "19", "300.00", code="PSL01", period="week", start_date=D(2026, 11, 16))
    assert validate(clean).valid

    dated = make_roe(org)
    add_payment(dated, "17A", "800.00", code="2", start_date=D(2026, 11, 1))
    add_payment(dated, "17C", "0.00", code="E00")
    found = codes_by_block(dated)
    assert found["17A"] == ["roe.v.vacation_dates"]
    assert found["17C"] == ["roe.v.amount"]


def test_amended_roe_must_amend_a_submitted_roe() -> None:
    org = roe_org()
    original = make_roe(org)
    amendment = make_roe(org, worker=original.worker, amends=original)
    assert codes_by_block(amendment)["2"] == ["roe.v.amends_not_submitted"]
