"""M-03-T04 — the leave balance ledger: append-only entries (accrual, taken, adjustment,
carry-over, expiry, payout).

Acceptance: balance = sum of entries (unit tests + a Hypothesis property). Also: days ↔ hours,
idempotent source keys, signs and reasons refused by the service and the database, append-only
at the model and the database (trigger), the running statement, the audit trail of adjustments,
organisation scoping and row-level security.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, ProgrammingError, connection, transaction
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from numo9.audit.models import AuditEvent
from numo9.leave import ledger
from numo9.leave.models import EntryKind, LeaveEntry, LeaveError
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.leave_helpers import policy
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = Decimal
JAN = dt.date(2026, 1, 31)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def setup(org: Organisation) -> dict[str, Any]:
    return {"worker": worker(org), "policy": policy(org)}


def code(error: LeaveError) -> str:
    return str(next(iter(error.error_dict.values()))[0].code)


def test_balance_is_the_sum_of_every_kind_of_entry(
    org: Organisation, setup: dict[str, Any]
) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        ledger.post(w, p, EntryKind.ACCRUAL, effective_date=JAN, days=D("10"))
        ledger.post(w, p, EntryKind.TAKEN, effective_date=dt.date(2026, 3, 2), days=D("-3"))
        ledger.adjust(w, p, effective_date=dt.date(2026, 4, 1), hours=D("1.5"), reason="Typo")
        ledger.post(w, p, EntryKind.PAYOUT, effective_date=dt.date(2026, 6, 30), days=D("-2"))
        ledger.post(w, p, EntryKind.CARRY_OVER, effective_date=dt.date(2026, 12, 31), days=D("-1"))
        ledger.post(w, p, EntryKind.EXPIRY, effective_date=dt.date(2027, 3, 31), days=D("-0.5"))
        total = ledger.balance(w, p)
        rows = list(LeaveEntry.objects.filter(worker=w, policy=p))
        assert total.days == sum(r.days for r in rows) == D("3.7")
        assert total.hours == sum(r.hours for r in rows) == D("27.75")
        assert total.entries == 6
        # as at a date: only the entries effective up to that day
        assert ledger.balance(w, p, as_of=dt.date(2026, 3, 2)).days == D("7")
        assert ledger.balance(w, p, as_of=dt.date(2025, 12, 31)) == ledger.LeaveBalance()


def test_days_and_hours_convert_with_the_policy_hours_per_day(org: Organisation) -> None:
    w = worker(org)
    p = policy(org, hours_per_day=D("8"))
    with org_context(org):
        a = ledger.post(w, p, EntryKind.ACCRUAL, effective_date=JAN, days=D("1.25")).entry
        b = ledger.post(w, p, EntryKind.ACCRUAL, effective_date=JAN, hours=D("3")).entry
        c = ledger.post(
            w, p, EntryKind.ACCRUAL, effective_date=JAN, days=D("1"), hours=D("7")
        ).entry
    assert (a.days, a.hours) == (D("1.25"), D("10.00"))
    assert (b.days, b.hours) == (D("0.375"), D("3.00"))
    assert (c.days, c.hours) == (D("1"), D("7"))  # both given: kept as given


def test_amount_in_dollars_is_held_when_given(org: Organisation, setup: dict[str, Any]) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        ledger.post(w, p, EntryKind.ACCRUAL, effective_date=JAN, hours=D("3"), amount=D("96.005"))
        ledger.post(w, p, EntryKind.ACCRUAL, effective_date=JAN, hours=D("3"))
        assert ledger.balance(w, p).amount == D("96.01")


def test_a_source_key_posts_once(org: Organisation, setup: dict[str, Any]) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        first = ledger.post(
            w, p, EntryKind.ACCRUAL, effective_date=JAN, days=D("1"), source_key="k"
        )
        again = ledger.post(
            w, p, EntryKind.ACCRUAL, effective_date=JAN, days=D("1"), source_key="k"
        )
        assert first.created and not again.created and again.entry.pk == first.entry.pk
        assert ledger.balance(w, p).days == D("1")
        # the database settles a race the service didn't see
        with transaction.atomic(), pytest.raises(IntegrityError):
            LeaveEntry.objects.bulk_create(
                [
                    LeaveEntry(
                        organisation=org,
                        worker=w,
                        policy=p,
                        kind="accrual",
                        effective_date=JAN,
                        days=D("1"),
                        hours=D("7.5"),
                        source_key="k",
                    )
                ]
            )


@pytest.mark.parametrize(
    ("kind", "fields", "expected"),
    [
        (EntryKind.ACCRUAL, {"days": D("-1")}, "leave.entry.sign"),
        (EntryKind.TAKEN, {"days": D("1")}, "leave.entry.sign"),
        (EntryKind.PAYOUT, {"days": D("2")}, "leave.entry.sign"),
        (EntryKind.ADJUSTMENT, {"days": D("1")}, "leave.entry.reason"),
        (EntryKind.ADJUSTMENT, {"days": D("0"), "reason": "x"}, "leave.entry.zero"),
        (EntryKind.ACCRUAL, {}, "leave.entry.zero"),
        (EntryKind.ACCRUAL, {"days": D("1"), "hours": D("-7.5")}, "leave.entry.sign"),
        ("bonus", {"days": D("1")}, "leave.entry.kind"),
    ],
)
def test_refused_entries(
    org: Organisation, setup: dict[str, Any], kind: str, fields: dict[str, Any], expected: str
) -> None:
    with org_context(org), pytest.raises(LeaveError) as caught:
        ledger.post(setup["worker"], setup["policy"], kind, effective_date=JAN, **fields)
    assert code(caught.value) == expected


def test_no_balance_for_unpaid_leave_or_another_organisations_policy(org: Organisation) -> None:
    w = worker(org)
    unpaid = policy(
        org,
        name="Unpaid",
        leave_type="unpaid",
        accrual_method="none",
        follows_rule=False,
        jurisdiction="",
    )
    with org_context(org), pytest.raises(LeaveError) as caught:
        ledger.post(w, unpaid, EntryKind.ACCRUAL, effective_date=JAN, days=D("1"))
    assert code(caught.value) == "leave.entry.no_balance"
    other = Organisation.objects.create(name="Other Co.")
    foreign = policy(other)
    with org_context(org), pytest.raises(LeaveError) as caught:
        ledger.post(w, foreign, EntryKind.ACCRUAL, effective_date=JAN, days=D("1"))
    assert code(caught.value) == "leave.entry.organisation"


@pytest.mark.parametrize(
    "fields",
    [
        {"kind": "taken", "days": D("1"), "hours": D("7.5")},  # taken adds
        {"kind": "accrual", "days": D("-1"), "hours": D("-7.5")},  # accrual removes
        {"kind": "adjustment", "days": D("1"), "hours": D("7.5")},  # no reason
        {"kind": "accrual", "days": D("1"), "hours": D("-7.5")},  # two signs
        {"kind": "holiday", "days": D("1"), "hours": D("7.5")},  # unknown kind
    ],
)
def test_database_checks(org: Organisation, setup: dict[str, Any], fields: dict[str, Any]) -> None:
    with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
        LeaveEntry.objects.bulk_create(
            [
                LeaveEntry(
                    organisation=org,
                    worker=setup["worker"],
                    policy=setup["policy"],
                    effective_date=JAN,
                    **fields,
                )
            ]
        )


def test_append_only_in_the_model_and_the_database(
    org: Organisation, setup: dict[str, Any]
) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        entry = ledger.post(w, p, EntryKind.ACCRUAL, effective_date=JAN, days=D("1")).entry
        entry.days = D("5")
        with pytest.raises(LeaveError) as caught:
            entry.save()
        assert code(caught.value) == "leave.entry.append_only"
        with pytest.raises(LeaveError):
            entry.delete()
        with pytest.raises(LeaveError):
            entry.soft_delete()
        with transaction.atomic(), pytest.raises(ProgrammingError, match="Cannot update or delete"):
            LeaveEntry.objects.filter(pk=entry.pk).update(days=D("5"))
        with transaction.atomic(), pytest.raises(ProgrammingError, match="Cannot update or delete"):
            LeaveEntry.objects.filter(pk=entry.pk).delete()
        assert LeaveEntry.objects.get(pk=entry.pk).days == D("1")


def test_statement_runs_the_balance_and_brings_it_forward(
    org: Organisation, setup: dict[str, Any]
) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        ledger.post(w, p, EntryKind.ACCRUAL, effective_date=dt.date(2025, 12, 31), days=D("3"))
        ledger.post(w, p, EntryKind.ACCRUAL, effective_date=dt.date(2026, 6, 26), days=D("5"))
        ledger.post(w, p, EntryKind.TAKEN, effective_date=dt.date(2026, 7, 13), days=D("-3"))
        lines = ledger.statement(w, p, year=2026)
        assert [(line.days, line.hours) for line in lines] == [
            (D("8"), D("60")),
            (D("5"), D("37.5")),
        ]
        assert [line.days for line in ledger.statement(w, p)] == [D("3"), D("8"), D("5")]


def test_an_adjustment_is_audited_with_its_reason(org: Organisation, setup: dict[str, Any]) -> None:
    w, p = setup["worker"], setup["policy"]
    with org_context(org):
        entry = ledger.adjust(
            w,
            p,
            effective_date=dt.date(2026, 12, 2),
            hours=D("1.5"),
            reason="Correction: 1.5 h of a March request not taken",
        )
    event = AuditEvent.objects.unscoped(reason="test").get(
        object_type="leave.LeaveEntry", object_id=str(entry.public_id)
    )
    assert event.action == "leave.leaveentry.created"
    assert event.changes["reason"][1] == "Correction: 1.5 h of a March request not taken"
    assert event.changes["kind"][1] == "adjustment"


def test_scoped_to_the_organisation_and_row_level_security(
    org: Organisation, setup: dict[str, Any]
) -> None:
    with org_context(org):
        ledger.post(setup["worker"], setup["policy"], "accrual", effective_date=JAN, days=D("1"))
    with org_context(Organisation.objects.create(name="Other Co.")):
        assert LeaveEntry.objects.count() == 0
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class "
            "WHERE relname = 'leave_leaveentry'"
        )
        assert cursor.fetchone() == (True, True)


KINDS = st.sampled_from(
    [
        EntryKind.ACCRUAL,
        EntryKind.TAKEN,
        EntryKind.ADJUSTMENT,
        EntryKind.CARRY_OVER,
        EntryKind.EXPIRY,
        EntryKind.PAYOUT,
    ]
)
STEPS = st.lists(
    st.tuples(
        KINDS,
        st.decimals(min_value=D("0.0001"), max_value=D("40"), places=4),
        st.integers(0, 730),
        st.booleans(),  # given in hours rather than days
    ),
    max_size=15,
)


@settings(
    max_examples=40,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)
@given(steps=STEPS, cut=st.integers(0, 730))
def test_property_balance_is_the_sum_of_entries(
    org: Organisation, setup: dict[str, Any], steps: list[tuple[str, Decimal, int, bool]], cut: int
) -> None:
    w, p = setup["worker"], setup["policy"]
    start = dt.date(2026, 1, 1)
    with org_context(org), transaction.atomic():
        sid = transaction.savepoint()
        for kind, size, offset, in_hours in steps:
            signed = size if kind == EntryKind.ACCRUAL else -size
            if kind == EntryKind.ADJUSTMENT and offset % 2:
                signed = size  # adjustments go both ways
            hours = (signed * 7).quantize(D("0.01")) if in_hours else None
            if in_hours and hours == 0:
                continue
            ledger.post(
                w,
                p,
                kind,
                effective_date=start + dt.timedelta(days=offset),
                reason="r",
                days=None if in_hours else signed,
                hours=hours,
            )
        rows = list(LeaveEntry.objects.filter(worker=w, policy=p))
        total = ledger.balance(w, p)
        assert total.days == sum((r.days for r in rows), D("0"))
        assert total.hours == sum((r.hours for r in rows), D("0"))
        assert total.entries == len(rows)
        day = start + dt.timedelta(days=cut)
        assert ledger.balance(w, p, as_of=day).days == sum(
            (r.days for r in rows if r.effective_date <= day), D("0")
        )
        lines = ledger.statement(w, p)
        assert (lines[-1].days if lines else D("0")) == total.days
        transaction.savepoint_rollback(sid)
