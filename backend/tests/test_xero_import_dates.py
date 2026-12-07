"""T-01-T11 — date-format detector: day first vs month first decided by an unambiguous row
(REFINED journals "03-06-2026" read as 3 Jun 2026 because another row has 15-06-2026), ISO and
"26 Oct 2026" read on their own, all-ambiguous files read day first and flagged; Hypothesis over
random dates."""

from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.xero_import.dates import DMY, MDY, TEXT, YMD, detect_format, parse_date
from numo9.xero_import.dialect import inspect
from tests.xero_import_helpers import fixture_bytes


def test_refined_journals_day_first() -> None:
    found = inspect(fixture_bytes("manual_journals", "refined_manual_journals.csv"), "j.csv")
    values = [(number, cells["*Date"]) for number, cells in found.records()]
    decision = detect_format(values)
    assert (decision.format, decision.value, decision.ambiguous) == (DMY, "15-06-2026", False)
    assert decision.row == 7
    assert parse_date("03-06-2026", decision.format) == dt.date(2026, 6, 3)


def test_month_first_iso_and_text() -> None:
    assert detect_format([(2, "06/03/2026"), (3, "06/15/2026")]).format == MDY
    assert parse_date("06/15/2026", MDY) == dt.date(2026, 6, 15)
    assert detect_format([(2, "2026-06-03")]).format == YMD
    assert detect_format([(2, "26 Oct 2026"), (3, "3 Jun 2026")]).format == TEXT
    assert parse_date("26 Oct 2026", TEXT) == dt.date(2026, 10, 26)
    assert parse_date("26 octobre 2026", TEXT) == dt.date(2026, 10, 26)
    assert parse_date("Oct 26, 2026", DMY) == dt.date(2026, 10, 26)
    assert parse_date("2026-06-03T00:00:00", MDY) == dt.date(2026, 6, 3)
    assert parse_date("31/02/2026", DMY) is None and parse_date("soon", DMY) is None


def test_all_ambiguous_defaults_to_day_first_and_flags() -> None:
    decision = detect_format([(2, "03/06/2026"), (3, "04/06/2026"), (4, "")])
    assert (decision.format, decision.ambiguous, decision.row, decision.checked) == (
        DMY,
        True,
        None,
        2,
    )
    bad = detect_format([(2, "not a date"), (3, "11/12/2026")])
    assert bad.unreadable == 1


@settings(max_examples=200, deadline=None)
@given(
    st.lists(st.dates(dt.date(2000, 1, 1), dt.date(2099, 12, 31)), min_size=1, max_size=20),
    st.sampled_from(["-", "/", "."]),
    st.booleans(),
)
def test_random_dates_round_trip(days: list[dt.date], separator: str, month_first: bool) -> None:
    def written(day: dt.date) -> str:
        parts = (day.month, day.day) if month_first else (day.day, day.month)
        return f"{parts[0]:02d}{separator}{parts[1]:02d}{separator}{day.year}"

    decision = detect_format((n, written(day)) for n, day in enumerate(days, start=2))
    unambiguous = [d for d in days if d.day > 12 and d.day != d.month]
    if unambiguous:
        assert decision.format == (MDY if month_first else DMY) and not decision.ambiguous
        assert [parse_date(written(d), decision.format) for d in days] == days
    else:
        assert decision.format == DMY and decision.ambiguous


@pytest.mark.django_db
def test_decision_stored_on_the_file_and_editable(s3: str, clamd: object) -> None:
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.test import Client

    from numo9.tenancy.models import Organisation
    from tests.journal_helpers import people

    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/imports/xero/batches"
    batch = client.post(base, {"conversion_date": "2026-07-01"}, content_type="application/json")
    url = f"{base}/{batch.json()['id']}/files"
    data = fixture_bytes("manual_journals", "refined_manual_journals.csv")
    body = client.post(url, {"file": SimpleUploadedFile("j.csv", data)}).json()["files"][0]
    assert body["date_format"] == "dmy"
    # Row 2's PostedOn (15-06-2026) is unambiguous already: it decides for the whole file.
    assert (body["check"]["dates"]["row"], body["check"]["dates"]["value"]) == (2, "15-06-2026")
    assert not body["check"]["dates"]["ambiguous"]
    report = fixture_bytes("account_transactions", "refined_account_transactions.csv")
    lines = client.post(url, {"file": SimpleUploadedFile("at.csv", report)}).json()["files"][0]
    assert lines["date_format"] == "text"
    changed = client.patch(
        f"{url}/{body['id']}", {"date_format": "mdy"}, content_type="application/json"
    )
    assert changed.status_code == 200 and changed.json()["date_format"] == "mdy"
    retyped = client.patch(
        f"{url}/{body['id']}", {"export_type": "bills"}, content_type="application/json"
    )
    assert retyped.json()["export_type"] == "bills"
    bad = client.patch(
        f"{url}/{body['id']}", {"date_format": "ddd"}, content_type="application/json"
    )
    assert bad.status_code == 400
