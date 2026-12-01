"""I-01-T02 — ``CCAClass``: Schedule II classes as effective-dated platform data.

Acceptance: the migration applies (the table exists and takes rows) and (class_no,
effective_from) is unique — by the model and by the database. Also: the rate / method rules,
overlapping versions refused, the version in force on a day, the picker label, and the model is
on the platform allow-list (not organisation data). Class numbers 97–99 are used so the seeded
starter set (I-01-T03) never collides.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.assets.models import AssetsError, CCAClass, DepreciationMethod, cca_sort_key, class_on
from numo9.tenancy.checks import PLATFORM_MODELS

pytestmark = pytest.mark.django_db


def make(class_no: str = "99", **kwargs: Any) -> CCAClass:
    values: dict[str, Any] = {
        "description": "Test property",
        "rate": Decimal("20.00"),
        "effective_from": dt.date(2020, 1, 1),
        **kwargs,
    }
    row = CCAClass(class_no=class_no, **values)
    row.save()
    return row


def codes_of(error: AssetsError, field: str) -> list[str]:
    return [str(e.code) for e in error.error_dict[field]]


def test_migration_applied_the_table_and_its_constraints() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT conname FROM pg_constraint WHERE conrelid = 'assets_ccaclass'::regclass"
        )
        names = {row[0] for row in cursor.fetchall()}
    assert {
        "assets_ccaclass_unique_start",
        "assets_ccaclass_db_needs_rate",
        "assets_ccaclass_rate_range",
        "assets_ccaclass_dates_ordered",
    } <= names


def test_class_no_and_start_are_unique_in_the_database() -> None:
    make("99")
    with transaction.atomic(), pytest.raises(IntegrityError):
        CCAClass.objects.bulk_create(
            [
                CCAClass(
                    class_no="99",
                    description="Copy",
                    rate=Decimal("30"),
                    effective_from=dt.date(2020, 1, 1),
                )
            ]
        )


def test_the_same_start_is_refused_by_the_model_naming_the_version() -> None:
    make("99")
    with pytest.raises(AssetsError) as refused:
        make("99", rate=Decimal("30"))
    assert codes_of(refused.value, "effective_from") == ["assets.cca_class.overlap"]
    assert "2020-01-01" in str(refused.value)


def test_a_new_version_after_the_old_one_ends_is_fine() -> None:
    old = make("99", cost_cap=Decimal("37000"), effective_to=dt.date(2024, 12, 31))
    new = make("99", cost_cap=Decimal("38000"), effective_from=dt.date(2025, 1, 1))
    assert old.pk != new.pk
    assert class_on("99", dt.date(2024, 6, 30)) == old
    assert class_on("99", dt.date(2025, 1, 1)) == new
    assert class_on("99", dt.date(2019, 12, 31)) is None  # before the class existed


def test_an_overlapping_open_version_is_refused() -> None:
    make("99", effective_to=dt.date(2024, 12, 31))
    with pytest.raises(AssetsError) as refused:
        make("99", effective_from=dt.date(2024, 6, 1))
    assert codes_of(refused.value, "effective_from") == ["assets.cca_class.overlap"]


def test_an_ended_class_is_not_in_force_after_its_last_day() -> None:
    ended = make("98", effective_to=dt.date(2025, 12, 31))
    assert ended.in_force_on(dt.date(2025, 12, 31))
    assert not ended.in_force_on(dt.date(2026, 1, 1))
    assert not CCAClass.objects.on(dt.date(2026, 1, 1)).filter(class_no="98").exists()


@pytest.mark.parametrize(
    ("values", "field", "code"),
    [
        ({"class_no": "Class 8"}, "class_no", "assets.cca_class.class_no"),
        ({"description": "  "}, "description", "assets.cca_class.description_required"),
        ({"rate": Decimal("0")}, "rate", "assets.cca_class.rate"),
        ({"rate": Decimal("120")}, "rate", "assets.cca_class.rate"),
        ({"rate": None}, "rate", "assets.cca_class.rate_required"),
        ({"cost_cap": Decimal("-1")}, "cost_cap", "assets.cca_class.cost_cap"),
        ({"effective_to": dt.date(2019, 1, 1)}, "effective_to", "assets.cca_class.dates"),
        ({"method": "xx"}, "method", "assets.cca_class.method"),
    ],
)
def test_invalid_rows_are_refused_with_a_field_error(
    values: dict[str, Any], field: str, code: str
) -> None:
    class_no = values.pop("class_no", "99")
    with pytest.raises(AssetsError) as refused:
        make(class_no, **values)
    assert code in codes_of(refused.value, field)


def test_a_straight_line_class_may_have_no_rate() -> None:
    lease = make("97", rate=None, method=DepreciationMethod.STRAIGHT_LINE)
    assert lease.rate is None
    assert lease.rate_label == "straight-line over the term"


def test_the_database_refuses_a_declining_balance_class_without_a_rate() -> None:
    with transaction.atomic(), pytest.raises(IntegrityError):
        CCAClass.objects.bulk_create(
            [CCAClass(class_no="99", description="Raw", effective_from=dt.date(2020, 1, 1))]
        )


def test_label_and_numeric_order() -> None:
    row = make("99", description="furniture, fixtures, most equipment")
    assert row.label == "Class 99 — furniture, fixtures, most equipment · 20 % declining balance"
    assert [cca_sort_key(n) for n in ("1", "8", "10", "10.1", "14.1", "55")] == [
        100,
        800,
        1000,
        1001,
        1401,
        5500,
    ]
    assert row.sort_key == 9900


def test_cca_classes_are_platform_data_not_organisation_data() -> None:
    assert "assets.CCAClass" in PLATFORM_MODELS
    assert not any(f.name == "organisation" for f in CCAClass._meta.get_fields())
