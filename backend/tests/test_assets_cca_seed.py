"""I-01-T03 — ``seed_cca_classes``: the Schedule II starter set as data.

Acceptance: Class 8 is 20 % declining balance on 2026-06-30; a re-run of the command adds 0 rows.
Also: the business-rule rates of every starter class, the effective-dated versions (Class 10.1
cost limits by year, Class 53 ending in 2025, Class 50 at 45 % then 55 %), every seeded row
passes the model's own validation (no overlapping versions), and the classes are there after a
migrate / flush (post_migrate).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command

from numo9.assets.cca import load_cca_seed, seed_cca_classes
from numo9.assets.models import CCAClass, DepreciationMethod, class_on

pytestmark = pytest.mark.django_db

DAY = dt.date(2026, 6, 30)
DB, SL = DepreciationMethod.DECLINING_BALANCE, DepreciationMethod.STRAIGHT_LINE


def run_command() -> str:
    out = StringIO()
    call_command("seed_cca_classes", stdout=out)
    return out.getvalue()


def test_class_8_is_20_percent_declining_balance_on_30_june_2026() -> None:
    run_command()
    class_8 = class_on("8", DAY)
    assert class_8 is not None
    assert (class_8.rate, class_8.method) == (Decimal("20.00"), DB)
    assert class_8.label == (
        "Class 8 — furniture, fixtures, most equipment and machinery not in another class"
        " · 20 % declining balance"
    )


def test_a_re_run_adds_no_rows() -> None:
    run_command()
    before = CCAClass.objects.count()
    out = run_command()
    assert CCAClass.objects.count() == before
    assert "0 added" in out
    assert seed_cca_classes() == 0


def test_an_empty_table_gets_every_starter_row() -> None:
    CCAClass.objects.all().delete()
    out = run_command()
    expected = len(load_cca_seed()["classes"])
    assert CCAClass.objects.count() == expected
    assert f"{expected} added" in out


def test_existing_rows_are_never_changed() -> None:
    class_8 = class_on("8", DAY)
    assert class_8 is not None
    CCAClass.objects.filter(pk=class_8.pk).update(description="Edited by the platform team")
    run_command()
    class_8.refresh_from_db()
    assert class_8.description == "Edited by the platform team"


@pytest.mark.parametrize(
    ("class_no", "rate", "method"),
    [
        ("1", "4.00", DB),
        ("8", "20.00", DB),
        ("10", "30.00", DB),
        ("10.1", "30.00", DB),
        ("12", "100.00", DB),
        ("13", None, SL),
        ("14.1", "5.00", DB),
        ("43", "30.00", DB),
        ("50", "55.00", DB),
        ("54", "30.00", DB),
        ("55", "40.00", DB),
    ],
)
def test_business_rule_rates_on_30_june_2026(class_no: str, rate: str | None, method: str) -> None:
    found = class_on(class_no, DAY)
    assert found is not None, class_no
    assert found.rate == (Decimal(rate) if rate else None)
    assert found.method == method


def test_class_53_is_50_percent_until_the_end_of_2025_only() -> None:
    in_2025 = class_on("53", dt.date(2025, 6, 30))
    assert in_2025 is not None and in_2025.rate == Decimal("50.00")
    assert class_on("53", dt.date(2026, 1, 1)) is None


def test_class_10_1_cost_limit_follows_the_year_of_acquisition() -> None:
    limits = {
        year: class_on("10.1", dt.date(year, 6, 30)).cost_cap  # type: ignore[union-attr]
        for year in (2021, 2022, 2023, 2024, 2025, 2026)
    }
    assert limits == {
        2021: Decimal("30000.00"),
        2022: Decimal("34000.00"),
        2023: Decimal("36000.00"),
        2024: Decimal("37000.00"),
        2025: Decimal("38000.00"),
        2026: Decimal("39000.00"),
    }
    class_54 = class_on("54", DAY)
    assert class_54 is not None and class_54.cost_cap == Decimal("61000.00")


def test_class_50_rate_changed_on_28_january_2009() -> None:
    assert class_on("50", dt.date(2009, 1, 27)).rate == Decimal("45.00")  # type: ignore[union-attr]
    assert class_on("50", dt.date(2009, 1, 28)).rate == Decimal("55.00")  # type: ignore[union-attr]


def test_flags_half_year_exemption_and_immediate_expensing_exclusions() -> None:
    on_day = {row.class_no: row for row in CCAClass.objects.on(DAY)}
    assert on_day["8"].half_year_rule and not on_day["12"].half_year_rule
    assert {no for no, row in on_day.items() if not row.immediate_expensing_eligible} == {
        "1",
        "6",
        "14.1",
        "17",
    }
    assert not on_day["54"].aii_eligible and on_day["8"].aii_eligible


def test_every_seeded_row_passes_the_model_rules() -> None:
    for row in CCAClass.objects.all():
        row.clean()  # raises on a bad rate, dates or an overlapping version
    in_force = list(CCAClass.objects.on(DAY).values_list("class_no", flat=True))
    assert len(in_force) == len(set(in_force))  # one version per class on any day


def test_numeric_order_of_the_list() -> None:
    order = list(CCAClass.objects.on(DAY).values_list("class_no", flat=True))
    assert order[:5] == ["1", "6", "8", "10", "10.1"]
    assert order[-2:] == ["54", "55"]
