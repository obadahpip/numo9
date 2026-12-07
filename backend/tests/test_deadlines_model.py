"""O-04-T02 — the ``Deadline`` model and its migration. Acceptance: the natural key is unique (a
second row with the same key is refused by the database), the type and status enums are checked,
only custom entries are not derived."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from numo9.deadlines.keys import natural_key
from numo9.deadlines.models import Deadline, DeadlineStatus, DeadlineType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.deadline_helpers import seeded  # noqa: F401 - fixture

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("seeded")]

DUE = dt.date(2026, 7, 31)


def _row(org: Organisation, **values: object) -> Deadline:
    defaults: dict[str, object] = {
        "organisation": org,
        "type": DeadlineType.GST_HST_RETURN,
        "label": "GST/HST return",
        "due_date": DUE,
        "due_at": timezone.now(),
        "natural_key": natural_key(org, "gst_hst_return", None, dt.date(2026, 4, 1)),
    }
    defaults.update(values)
    return Deadline(**defaults)


def test_type_enum_is_the_card_list() -> None:
    assert DeadlineType.values == [
        "gst_hst_return",
        "gst_hst_payment",
        "qst_return",
        "qst_payment",
        "payroll_remittance",
        "corp_instalment",
        "corp_balance_due",
        "t2",
        "t4",
        "t4a",
        "t5",
        "rl1",
        "engagement",
        "custom",
    ]
    assert DeadlineStatus.values == ["upcoming", "due_soon", "overdue", "filed", "paid"]


def test_natural_key_format() -> None:
    org = Organisation.objects.create(name="Keys Ltd.")
    assert natural_key(org, "t2", None, dt.date(2026, 1, 1)) == f"{org.public_id}:t2:-:2026-01-01"
    assert natural_key(org, "custom", None, "abc").endswith(":custom:-:abc")
    assert natural_key(org, "gst_hst_payment", None, DUE, "i2").endswith(":2026-07-31:i2")


def test_unique_natural_key_enforced() -> None:
    org = Organisation.objects.create(name="Unique Ltd.")
    with org_context(org):
        _row(org, amount=Decimal("10.00")).save()
        with pytest.raises(IntegrityError), transaction.atomic():
            _row(org).save()
        assert Deadline.objects.count() == 1


def test_type_and_status_checked_by_database() -> None:
    org = Organisation.objects.create(name="Checks Ltd.")
    with org_context(org):
        with pytest.raises(IntegrityError), transaction.atomic():
            _row(org, type="gst", natural_key="x1").save()
        with pytest.raises(IntegrityError), transaction.atomic():
            _row(org, status="late", natural_key="x2").save()
        with pytest.raises(IntegrityError), transaction.atomic():
            _row(
                org,
                natural_key="x3",
                period_start=dt.date(2026, 2, 1),
                period_end=dt.date(2026, 1, 1),
            ).save()


def test_only_custom_entries_are_not_derived() -> None:
    org = Organisation.objects.create(name="Custom Ltd.")
    with org_context(org):
        custom = _row(org, type=DeadlineType.CUSTOM, derived=False, natural_key="c1")
        custom.save()
        assert custom.editable and not _row(org).editable
        with pytest.raises(IntegrityError), transaction.atomic():
            _row(org, type=DeadlineType.CUSTOM, derived=True, natural_key="c2").save()
        with pytest.raises(IntegrityError), transaction.atomic():
            _row(org, derived=False, natural_key="c3").save()


def test_migration_created_the_table_and_constraints() -> None:
    with connection.cursor() as cursor:
        constraints = connection.introspection.get_constraints(cursor, "deadlines_deadline")
    assert "deadline_natural_key_unique" in constraints
    assert constraints["deadline_natural_key_unique"]["unique"]
    assert {"deadline_org_due_idx", "deadline_due_org_idx"} <= set(constraints)
