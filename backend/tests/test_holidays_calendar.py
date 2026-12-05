"""N-13-T02 — ``StatHolidayCalendar`` + seed 2026–2027 for the 13 provinces and territories and
federal, editable; the calendar service later tasks read.

Acceptance: ON 2026 has 9 public holidays; editable. Also: every jurisdiction's list, Victoria Day
per province (M-03-T08 reference: a 5-day request spanning Victoria Day counts 4), observed days
for weekend holidays, platform edits, organisation additions / hidden days (audited, isolated by
row-level security), a missing year raised, seed idempotent and flagged "client to confirm".
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.audit.models import AuditEvent
from numo9.holidays.models import (
    HolidayError,
    OrgHolidayAction,
    OrgStatHoliday,
    StatHoliday,
    StatHolidayCalendar,
)
from numo9.holidays.seed import load_seed, seed_calendars
from numo9.holidays.services import (
    HolidayCalendarMissing,
    days_off_between,
    holidays_between,
    holidays_in_year,
    is_stat_holiday,
    working_days_between,
)
from numo9.payroll.jurisdictions import ALL_JURISDICTIONS
from numo9.tenancy.checks import PLATFORM_MODELS
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db
D = dt.date

COUNTS_2026 = {
    "FED": 10, "AB": 9, "BC": 11, "MB": 9, "NB": 8, "NL": 6, "NS": 6,
    "NT": 11, "NU": 11, "ON": 9, "PE": 8, "QC": 8, "SK": 10, "YT": 11,
}  # fmt: skip
VICTORIA_DAY = ("FED", "AB", "BC", "MB", "ON", "SK", "NT", "NU", "YT")


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def code(error: HolidayError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def add_org_day(org: Organisation, **fields: object) -> OrgStatHoliday:
    with org_context(org):
        change = OrgStatHoliday(organisation=org, **fields)
        change.save()
        return change


# ---- seed ----------------------------------------------------------------------------------------


def test_seed_has_2026_and_2027_for_13_jurisdictions_and_federal() -> None:
    assert len(ALL_JURISDICTIONS) == 14
    for year in (2026, 2027):
        calendars = StatHolidayCalendar.objects.filter(year=year)
        assert set(calendars.values_list("jurisdiction", flat=True)) == set(ALL_JURISDICTIONS)
    assert StatHolidayCalendar.objects.count() == len(load_seed()["calendars"]) == 28
    assert not StatHolidayCalendar.objects.filter(client_confirmed=True).exists()
    assert all(c.source and "Confidence" in c.note for c in StatHolidayCalendar.objects.all())
    assert {"holidays.StatHolidayCalendar", "holidays.StatHoliday"} <= PLATFORM_MODELS


def test_ontario_2026_has_the_9_public_holidays() -> None:
    days = holidays_in_year("ON", 2026)
    assert [(h.code, h.date) for h in days] == [
        ("new_years_day", D(2026, 1, 1)),
        ("family_day", D(2026, 2, 16)),
        ("good_friday", D(2026, 4, 3)),
        ("victoria_day", D(2026, 5, 18)),
        ("canada_day", D(2026, 7, 1)),
        ("labour_day", D(2026, 9, 7)),
        ("thanksgiving", D(2026, 10, 12)),
        ("christmas_day", D(2026, 12, 25)),
        ("boxing_day", D(2026, 12, 26)),
    ]
    assert all(h.origin == "platform" for h in days)


@pytest.mark.parametrize("year", [2026, 2027])
def test_every_jurisdiction_has_its_statutory_list(year: int) -> None:
    counts = {j: len(holidays_in_year(j, year)) for j in ALL_JURISDICTIONS}
    assert counts == COUNTS_2026
    assert {h.code for h in holidays_in_year("FED", year)} == {
        "new_years_day", "good_friday", "victoria_day", "canada_day", "labour_day",
        "truth_and_reconciliation_day", "thanksgiving", "remembrance_day", "christmas_day",
        "boxing_day",
    }  # fmt: skip
    # statute-specific days
    assert "remembrance_day" not in {h.code for h in holidays_in_year("NS", year)}
    assert "remembrance_day" not in {h.code for h in holidays_in_year("ON", year)}
    assert "boxing_day" not in {h.code for h in holidays_in_year("BC", year)}
    assert {"fete_nationale", "national_patriots_day"} <= {
        h.code for h in holidays_in_year("QC", year)
    }
    assert "nunavut_day" in {h.code for h in holidays_in_year("NU", year)}
    assert "discovery_day" in {h.code for h in holidays_in_year("YT", year)}


@pytest.mark.parametrize(("year", "day"), [(2026, D(2026, 5, 18)), (2027, D(2027, 5, 24))])
def test_victoria_day_per_province(year: int, day: dt.date) -> None:
    assert day.weekday() == 0 and D(year, 5, 18) <= day <= D(year, 5, 24)
    for j in VICTORIA_DAY:
        assert is_stat_holiday(day, j), j
        assert holidays_between(day, day, j)[0].code == "victoria_day"
    assert is_stat_holiday(day, "QC")  # National Patriots' Day, the same Monday
    assert holidays_between(day, day, "QC")[0].name == "National Patriots' Day"
    for j in ("NB", "NL", "NS", "PE"):
        assert not is_stat_holiday(day, j), j


@pytest.mark.parametrize("monday", [D(2026, 5, 18), D(2027, 5, 24)])
def test_five_day_request_spanning_victoria_day_counts_4(monday: dt.date) -> None:
    friday = monday + dt.timedelta(days=4)
    assert working_days_between(monday, friday, "ON") == 4
    assert working_days_between(monday, friday, "QC") == 4
    assert working_days_between(monday, friday, "NS") == 5


def test_weekend_holidays_have_their_observed_day() -> None:
    boxing = next(h for h in holidays_in_year("ON", 2026) if h.code == "boxing_day")
    assert (boxing.date, boxing.observed_on) == (D(2026, 12, 26), D(2026, 12, 28))
    assert is_stat_holiday(D(2026, 12, 26), "ON") and is_stat_holiday(D(2026, 12, 28), "ON")
    assert not is_stat_holiday(D(2026, 12, 28), "AB")  # no Boxing Day in Alberta
    # 2027: Christmas on Saturday → Monday 27, Boxing Day on Sunday → Tuesday 28
    on_2027 = {h.code: h.observed_on for h in holidays_in_year("ON", 2027)}
    assert on_2027["christmas_day"] == D(2027, 12, 27)
    assert on_2027["boxing_day"] == D(2027, 12, 28)
    ab_2027 = {h.code: h.observed_on for h in holidays_in_year("AB", 2027)}
    assert ab_2027["christmas_day"] == D(2027, 12, 27)
    assert not is_stat_holiday(D(2027, 12, 28), "AB")
    # National Indigenous Peoples Day, Sunday 2026-06-21 → Monday 22 (NT, YT)
    assert is_stat_holiday(D(2026, 6, 22), "NT") and is_stat_holiday(D(2026, 6, 22), "YT")
    for c in StatHoliday.objects.all():
        assert c.observed_on.weekday() < 5 and c.observed_on >= c.date


def test_leave_request_across_the_year_end() -> None:
    """Wireframe M-03.2: Dec 21, 2026 – Jan 1, 2027 in Ontario = 7 working days."""
    start, end = D(2026, 12, 21), D(2027, 1, 1)
    assert [h.code for h in holidays_between(start, end, "ON")] == [
        "christmas_day",
        "boxing_day",
        "new_years_day",
    ]
    assert days_off_between(start, end, "ON") == {
        D(2026, 12, 25), D(2026, 12, 26), D(2026, 12, 28), D(2027, 1, 1),
    }  # fmt: skip
    assert working_days_between(start, end, "ON") == 7
    assert working_days_between(end, start, "ON") == 0
    # a custom work week (Tuesday–Saturday)
    assert working_days_between(start, end, "ON", work_week={1, 2, 3, 4, 5}) == 6


def test_a_missing_year_is_raised_never_read_as_no_holidays() -> None:
    with pytest.raises(HolidayCalendarMissing) as error:
        working_days_between(D(2028, 5, 1), D(2028, 5, 31), "ON")
    assert error.value.code == "holidays.calendar_missing"
    assert (error.value.jurisdiction, error.value.year) == ("ON", 2028)
    # January 2026 reads 2025 only when that calendar exists (it doesn't)
    assert [h.code for h in holidays_between(D(2026, 1, 1), D(2026, 1, 2), "ON")] == [
        "new_years_day"
    ]


def test_french_names() -> None:
    days = {h.code: h for h in holidays_in_year("MB", 2026)}
    assert days["family_day"].label("en") == "Louis Riel Day"
    assert days["family_day"].label("fr-ca") == "Journée Louis-Riel"
    assert all(h.name_fr for h in StatHoliday.objects.all())


def test_seed_is_idempotent_and_keeps_platform_edits() -> None:
    victoria = StatHoliday.objects.get(calendar__jurisdiction="ON", calendar__year=2026,
                                       code="victoria_day")  # fmt: skip
    victoria.note = "edited"
    victoria.save()
    assert seed_calendars() == 0
    victoria.refresh_from_db()
    assert victoria.note == "edited"
    StatHolidayCalendar.objects.filter(jurisdiction="YT", year=2027).delete()
    assert seed_calendars() == 1
    assert len(holidays_in_year("YT", 2027)) == 11


# ---- platform edits ------------------------------------------------------------------------------


def test_platform_calendar_is_editable() -> None:
    calendar = StatHolidayCalendar.objects.get(jurisdiction="ON", year=2026)
    # add a day (e.g. a one-off holiday proclaimed by the province)
    StatHoliday(calendar=calendar, name="Provincial day of mourning", date=D(2026, 9, 18)).save()
    added = next(h for h in holidays_in_year("ON", 2026) if h.date == D(2026, 9, 18))
    assert added.code == "provincial_day_of_mourning" and added.observed_on == added.date
    # move a day
    family = calendar.holidays.get(code="family_day")
    family.date = family.observed_on = D(2026, 2, 17)
    family.save()
    assert is_stat_holiday(D(2026, 2, 17), "ON") and not is_stat_holiday(D(2026, 2, 16), "ON")
    # remove a day
    calendar.holidays.get(code="provincial_day_of_mourning").delete()
    assert len(holidays_in_year("ON", 2026)) == 9
    # confirm
    calendar.confirm(D(2026, 12, 5))
    calendar.refresh_from_db()
    assert calendar.client_confirmed and calendar.confirmed_on == D(2026, 12, 5)


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"name": " ", "date": D(2026, 3, 2)}, "holidays.name"),
        ({"name": "X", "date": D(2027, 3, 2)}, "holidays.year_mismatch"),
        ({"name": "X", "date": D(2026, 3, 2), "observed_on": D(2026, 3, 1)}, "holidays.observed"),
        ({"name": "X", "date": D(2026, 3, 2), "observed_on": D(2026, 3, 9)}, "holidays.observed"),
        (
            {"name": "X", "date": D(2026, 3, 6), "observed_on": D(2026, 3, 7)},
            "holidays.observed_weekend",
        ),
    ],
)
def test_platform_holiday_validation(fields: dict[str, object], expected: str) -> None:
    calendar = StatHolidayCalendar.objects.get(jurisdiction="ON", year=2026)
    with pytest.raises(HolidayError) as error:
        StatHoliday(calendar=calendar, **fields).save()
    assert code(error.value) == expected


def test_calendar_validation_and_database_constraints() -> None:
    with pytest.raises(HolidayError) as error:
        StatHolidayCalendar(jurisdiction="XX", year=2026, source="s").save()
    assert code(error.value) == "holidays.jurisdiction"
    with pytest.raises(HolidayError) as error:
        StatHolidayCalendar(jurisdiction="ON", year=1999, source="s").save()
    assert code(error.value) == "holidays.year"
    with pytest.raises(HolidayError) as error:
        StatHolidayCalendar(
            jurisdiction="ON", year=2030, source="s", confirmed_on=D(2026, 1, 1)
        ).save()
    assert code(error.value) == "holidays.confirmed_on"
    with transaction.atomic(), pytest.raises(IntegrityError):
        StatHolidayCalendar.objects.bulk_create(
            [StatHolidayCalendar(jurisdiction="ON", year=2026, source="dup")]
        )
    calendar = StatHolidayCalendar.objects.get(jurisdiction="ON", year=2026)
    with transaction.atomic(), pytest.raises(IntegrityError):  # one holiday per day
        StatHoliday.objects.bulk_create(
            [
                StatHoliday(
                    calendar=calendar,
                    code="other",
                    name="Other",
                    date=D(2026, 7, 1),
                    observed_on=D(2026, 7, 1),
                )
            ]  # fmt: skip
        )
    with transaction.atomic(), pytest.raises(IntegrityError):  # observed day after the date
        StatHoliday.objects.bulk_create(
            [
                StatHoliday(
                    calendar=calendar,
                    code="early",
                    name="Early",
                    date=D(2026, 3, 3),
                    observed_on=D(2026, 3, 2),
                )
            ]  # fmt: skip
        )


# ---- organisation changes ------------------------------------------------------------------------


def test_organisation_adds_a_holiday(org: Organisation) -> None:
    change = add_org_day(
        org,
        jurisdiction="ON",
        action=OrgHolidayAction.ADD,
        name="Civic Holiday",
        date=D(2026, 8, 3),
        reason="Granted to all staff (employment contract)",
    )
    assert change.code == "civic_holiday" and change.observed_on == D(2026, 8, 3)
    days = holidays_in_year("ON", 2026, org)
    assert len(days) == 10
    civic = next(h for h in days if h.code == "civic_holiday")
    assert civic.origin == "organisation"
    week = (D(2026, 8, 3), D(2026, 8, 7))
    assert working_days_between(*week, "ON", org) == 4
    assert working_days_between(*week, "ON") == 5  # the platform calendar is unchanged
    with org_context(org):  # the active organisation is used by default
        assert is_stat_holiday(D(2026, 8, 3), "ON")


def test_quebec_employer_gives_easter_monday_instead_of_good_friday(org: Organisation) -> None:
    add_org_day(org, jurisdiction="QC", action=OrgHolidayAction.HIDE, date=D(2026, 4, 3),
                reason="Easter Monday chosen (LSA s. 60)")  # fmt: skip
    add_org_day(org, jurisdiction="QC", action=OrgHolidayAction.ADD, name="Easter Monday",
                name_fr="Lundi de Pâques", date=D(2026, 4, 6),
                reason="Easter Monday chosen (LSA s. 60)")  # fmt: skip
    assert not is_stat_holiday(D(2026, 4, 3), "QC", org)
    assert is_stat_holiday(D(2026, 4, 6), "QC", org)
    assert holidays_between(D(2026, 4, 6), D(2026, 4, 6), "QC", org)[0].label("fr") == (
        "Lundi de Pâques"
    )
    assert len(holidays_in_year("QC", 2026, org)) == 8
    other = Organisation.objects.create(name="Other Co.")
    assert is_stat_holiday(D(2026, 4, 3), "QC", other)
    assert not is_stat_holiday(D(2026, 4, 6), "QC", other)
    # 2027 is untouched by the 2026 changes
    assert is_stat_holiday(D(2027, 3, 26), "QC", org)


def test_organisation_change_validation(org: Organisation) -> None:
    base = {"jurisdiction": "ON", "date": D(2026, 8, 3)}
    cases = [
        ({**base, "action": "add", "name": "Civic Holiday", "reason": " "}, "holidays.reason"),
        ({**base, "action": "add", "name": "", "reason": "r"}, "holidays.name"),
        ({**base, "action": "hide", "reason": "r"}, "holidays.nothing_to_hide"),
        ({**base, "action": "move", "reason": "r"}, "holidays.action"),
        ({**base, "jurisdiction": "XX", "action": "add", "name": "n", "reason": "r"},
         "holidays.jurisdiction"),
        ({**base, "action": "add", "name": "n", "reason": "r", "observed_on": D(2026, 8, 1)},
         "holidays.observed"),
    ]  # fmt: skip
    for fields, expected in cases:
        with pytest.raises(HolidayError) as error:
            add_org_day(org, **fields)
        assert code(error.value) == expected, fields


def test_organisation_changes_are_audited_soft_deleted_and_isolated(org: Organisation) -> None:
    change = add_org_day(org, jurisdiction="ON", action="add", name="Civic Holiday",
                         date=D(2026, 8, 3), reason="Contract")  # fmt: skip
    with org_context(org):
        change.soft_delete()
    assert not is_stat_holiday(D(2026, 8, 3), "ON", org)
    add_org_day(
        org,
        jurisdiction="ON",
        action="add",
        name="Civic Holiday",
        date=D(2026, 8, 3),
        reason="Contract, again",
    )  # fmt: skip  — the day is free once deleted
    actions = list(
        AuditEvent.objects.unscoped(reason="test")
        .filter(object_type="holidays.OrgStatHoliday", object_id=str(change.public_id))
        .order_by("id")
        .values_list("action", flat=True)
    )
    assert actions == ["holidays.orgstatholiday.created", "holidays.orgstatholiday.deleted"]
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert OrgStatHoliday.objects.count() == 0
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'holidays_orgstatholiday'"
        )
        assert cursor.fetchone() == (True, True)
