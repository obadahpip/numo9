"""G-04-T02 — the QST registration on the filing-cycle engine (G-03a reuse, type QST).

Acceptance: QST periods are generated independently of GST — one organisation with a quarterly
GST/HST registration and a monthly QST registration gets two period series with their own
frequencies; switching, stopping, filing or adding an out-of-cycle period on one never changes
the other; a QST registration starting mid-year starts with a stub; QST due dates roll on
Quebec holidays; each QST period's return uses the FPZ-500 edition (G-04-T01).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.test import Client

from numo9.accounts.models import User
from numo9.ledger.template import load_template
from numo9.tax.filing_service import add_custom_period, switch_frequency
from numo9.tax.models import FilingCycle, FilingPeriod, TaxError
from numo9.tax.qst import qst_period_for, qst_periods, qst_registration
from numo9.tax.registrations import create_registration, summary
from numo9.tax.return_forms import form_for_period
from numo9.tax.stop_restart import stop
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
day = dt.date
TODAY = day(2026, 6, 1)
QST_NUMBER = "1234567890TQ0001"
RT_NUMBER = "123456782RT0001"


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Boulangerie Laval Inc.")


def spans(reg: Any) -> list[tuple[str, str, str, str]]:
    with org_context(reg.organisation):
        return [
            (p.start.isoformat(), p.end.isoformat(), p.kind, p.frequency)
            for p in FilingPeriod.objects.filter(registration=reg).order_by("start")
        ]


def snapshot(reg: Any) -> list[tuple[Any, ...]]:
    with org_context(reg.organisation):
        return list(
            FilingPeriod.objects.filter(registration=reg)
            .order_by("start")
            .values_list("pk", "start", "end", "kind", "status", "due_date", "sequence_no")
        )


JAN_1 = day(2026, 1, 1)


def both(org: Organisation, *, qst_start: dt.date = JAN_1) -> tuple[Any, Any]:
    gst = create_registration(
        org,
        type="rt",
        number=RT_NUMBER,
        effective_from=day(2026, 1, 1),
        frequency="quarterly",
        today=TODAY,
    )
    qst = create_registration(
        org,
        type="qst",
        number=QST_NUMBER,
        effective_from=qst_start,
        frequency="monthly",
        today=TODAY,
    )
    return gst, qst


def test_qst_periods_are_generated_independently_of_gst(org: Organisation) -> None:
    gst, qst = both(org)
    gst_spans, qst_spans = spans(gst), spans(qst)
    assert gst_spans[:2] == [
        ("2026-01-01", "2026-03-31", "regular", "quarterly"),
        ("2026-04-01", "2026-06-30", "regular", "quarterly"),
    ]
    assert qst_spans[:3] == [
        ("2026-01-01", "2026-01-31", "regular", "monthly"),
        ("2026-02-01", "2026-02-28", "regular", "monthly"),
        ("2026-03-01", "2026-03-31", "regular", "monthly"),
    ]
    # The same horizon (24 months ahead, to 30 Jun 2028), three times as many QST periods.
    assert gst_spans[-1][1] == qst_spans[-1][1] == "2028-06-30"
    assert (len(gst_spans), len(qst_spans)) == (10, 30)
    with org_context(org):
        assert [c.frequency for c in FilingCycle.objects.filter(registration=qst)] == ["monthly"]
        assert [c.frequency for c in FilingCycle.objects.filter(registration=gst)] == ["quarterly"]
    assert summary(qst, TODAY)["frequency"] == "monthly"  # type: ignore[index]
    assert summary(gst, TODAY)["frequency"] == "quarterly"  # type: ignore[index]
    # Due dates: one month after each period's own end (Revenu Québec deadlines).
    with org_context(org):
        january = FilingPeriod.objects.get(registration=qst, start=day(2026, 1, 1))
        q1 = FilingPeriod.objects.get(registration=gst, start=day(2026, 1, 1))
    assert (january.due_date, q1.due_date) == (day(2026, 3, 2), day(2026, 4, 30))  # 28 Feb: Sat


def test_switching_or_stopping_qst_leaves_gst_periods_untouched(org: Organisation) -> None:
    gst, qst = both(org)
    before = snapshot(gst)
    with org_context(org):
        switch_frequency(qst, "quarterly", day(2027, 1, 1), today=TODAY)
    assert spans(qst)[11:13] == [
        ("2026-12-01", "2026-12-31", "regular", "monthly"),
        ("2027-01-01", "2027-03-31", "regular", "quarterly"),
    ]
    user = User.objects.create_user("dana@laval.ca", name="Dana Lee")
    stop(qst, day(2027, 6, 30), "other", user=user, today=TODAY)
    assert spans(qst)[-1][:2] == ("2027-04-01", "2027-06-30")
    assert snapshot(gst) == before


def test_switching_gst_leaves_qst_periods_untouched(org: Organisation) -> None:
    gst, qst = both(org)
    before = snapshot(qst)
    with org_context(org):
        switch_frequency(gst, "monthly", day(2027, 1, 1), today=TODAY)
        add_custom_period(gst, day(2026, 7, 1), day(2026, 8, 15), today=TODAY)
    assert ("2026-07-01", "2026-08-15", "custom") in [r[:3] for r in spans(gst)]
    assert snapshot(qst) == before


def test_a_filed_period_locks_only_its_own_registration(org: Organisation) -> None:
    gst, qst = both(org)
    with org_context(org):
        FilingPeriod.objects.filter(registration=gst, end=day(2026, 6, 30)).update(status="filed")
        # GST/HST Q2 is filed: QST may still switch inside it (its own periods are open).
        switch_frequency(
            qst, "quarterly", day(2026, 5, 1), approval_ref="RQ-2026-0042", today=TODAY
        )
        with pytest.raises(TaxError) as refused:
            switch_frequency(
                gst, "monthly", day(2026, 5, 1), approval_ref="CRA-2026-7", today=TODAY
            )
    assert refused.value.code == "tax.filing.inside_filed"
    # The switch mid-quarter gives a stub to the fiscal quarter end, then regular quarters.
    assert ("2026-05-01", "2026-06-30", "stub", "quarterly") in spans(qst)


def test_qst_registration_starting_mid_year_starts_with_a_stub(org: Organisation) -> None:
    gst, qst = both(org, qst_start=day(2026, 3, 15))
    assert spans(qst)[0] == ("2026-03-15", "2026-03-31", "stub", "monthly")
    assert spans(qst)[1] == ("2026-04-01", "2026-04-30", "regular", "monthly")
    assert spans(gst)[0] == ("2026-01-01", "2026-03-31", "regular", "quarterly")
    assert qst_period_for(org, day(2026, 3, 10)) is None  # before the QST registration
    assert qst_period_for(org, day(2026, 3, 20)).start == day(2026, 3, 15)


def test_qst_due_dates_roll_on_quebec_holidays(org: Organisation) -> None:
    gst, qst = both(org)
    with org_context(org):
        # A period ending 24 May is due 24 June: Fête nationale in Quebec, a business day federally.
        add_custom_period(qst, day(2026, 5, 1), day(2026, 5, 24), today=TODAY)
        add_custom_period(gst, day(2026, 4, 1), day(2026, 5, 24), today=TODAY)
        on_qst = FilingPeriod.objects.get(registration=qst, end=day(2026, 5, 24))
        on_gst = FilingPeriod.objects.get(registration=gst, end=day(2026, 5, 24))
    assert (on_qst.due_date, on_gst.due_date) == (day(2026, 6, 25), day(2026, 6, 24))


def test_lookups_and_the_return_form_of_a_qst_period(org: Organisation) -> None:
    other = Organisation.objects.create(name="Ontario Only Ltd.")
    assert qst_registration(other) is None  # outside Quebec: no QST screens, nothing gated
    assert qst_period_for(other, day(2026, 6, 15)) is None
    gst, qst = both(org)
    assert qst_registration(org) == qst
    assert qst_registration(org, day(2025, 12, 31)) is None
    june = qst_period_for(org, day(2026, 6, 15))
    assert (june.start, june.end, june.registration_id) == (
        day(2026, 6, 1),
        day(2026, 6, 30),
        qst.pk,
    )
    beyond = qst_period_for(org, day(2029, 2, 10), today=TODAY)  # past the horizon: extended
    assert (beyond.start, beyond.end) == (day(2029, 2, 1), day(2029, 2, 28))
    assert [p.start.month for p in qst_periods(org, day(2026, 4, 15), day(2026, 6, 1))] == [4, 5, 6]
    with org_context(org):
        gst_q2 = FilingPeriod.objects.get(registration=gst, start=day(2026, 4, 1))
    assert form_for_period(june).code == "FPZ-500"
    assert form_for_period(gst_q2).code == "GST34"


def test_a_qst_registration_through_the_settings_api(org: Organisation) -> None:
    load_template(org, "QC")
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/tax/registrations"
    created = client.post(
        base,
        {
            "type": "qst",
            "number": QST_NUMBER,
            "effective_from": "2026-01-01",
            "frequency": "monthly",
        },
        content_type="application/json",
    )
    assert created.status_code == 201, created.content
    body = created.json()
    assert body["files_returns"] is True and body["filing"]["frequency"] == "monthly"
    periods = client.get(f"{base}/{body['id']}/periods").json()["results"]
    assert (periods[0]["start"], periods[0]["end"]) == ("2026-01-01", "2026-01-31")
