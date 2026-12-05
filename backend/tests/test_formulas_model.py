"""H-11-T02: the Formula model — one owner per scope, versions unique per key and owner, one
approved version per key / owner / effective date, approved versions immutable."""

from __future__ import annotations

import datetime as dt

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.formulas.models import Formula, FormulaImmutable, FormulaScope, FormulaStatus
from numo9.tenancy.models import Organisation, Practice

pytestmark = pytest.mark.django_db

DAY = dt.date(2026, 1, 1)


def make(**fields: object) -> Formula:
    values: dict[str, object] = {
        "key": "tests.model",
        "scope": FormulaScope.PLATFORM,
        "version": 1,
        "name": "Test",
        "expression": "a*2",
        "inputs": [{"name": "a", "label": "A", "unit": "units", "sample": "1"}],
        "output_unit": "units",
        "effective_from": DAY,
    }
    values.update(fields)
    if values.get("status") in (FormulaStatus.APPROVED, FormulaStatus.RETIRED):
        values.setdefault("approved_at", timezone.now())
    if values.get("status") == FormulaStatus.RETIRED:
        values.setdefault("retired_at", timezone.now())
    return Formula.objects.create(**values)


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def test_owner_must_match_scope(org: Organisation) -> None:
    practice = Practice.objects.create(name="North Star CPA")
    for bad in (
        {"scope": FormulaScope.ORGANISATION},
        {"scope": FormulaScope.PRACTICE, "organisation": org},
        {"scope": FormulaScope.PLATFORM, "organisation": org},
        {"scope": FormulaScope.ORGANISATION, "organisation": org, "practice": practice},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            make(**bad)
    make(scope=FormulaScope.ORGANISATION, organisation=org)
    make(scope=FormulaScope.PRACTICE, practice=practice)
    make()


def test_version_unique_per_key_and_owner_with_platform_nulls_equal(org: Organisation) -> None:
    make()
    with pytest.raises(IntegrityError), transaction.atomic():
        make()  # second platform v1: NULL owners compare equal
    make(version=2)
    make(key="tests.other")
    make(scope=FormulaScope.ORGANISATION, organisation=org)  # another owner may have v1


def test_one_approved_version_per_key_owner_and_date() -> None:
    make(status=FormulaStatus.APPROVED)
    with pytest.raises(IntegrityError), transaction.atomic():
        make(version=2, status=FormulaStatus.APPROVED)
    make(version=2, status=FormulaStatus.DRAFT)  # drafts on the same date are fine
    make(version=3, status=FormulaStatus.RETIRED)
    make(version=4, status=FormulaStatus.APPROVED, effective_from=dt.date(2027, 1, 1))


def test_status_dates_are_checked() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        Formula.objects.create(
            key="tests.model", scope=FormulaScope.PLATFORM, version=1, name="x",
            expression="1", effective_from=DAY, status=FormulaStatus.APPROVED,
        )  # fmt: skip
    with pytest.raises(IntegrityError), transaction.atomic():
        make(status=FormulaStatus.RETIRED, retired_at=None)


def test_approved_version_is_immutable_except_retirement() -> None:
    formula = make(status=FormulaStatus.APPROVED)
    formula.expression = "a*3"
    with pytest.raises(FormulaImmutable):
        formula.save()
    formula.refresh_from_db()
    formula.inputs = []
    with pytest.raises(FormulaImmutable):
        formula.save()
    formula.refresh_from_db()
    formula.status = FormulaStatus.DRAFT
    with pytest.raises(FormulaImmutable):
        formula.save()
    formula.refresh_from_db()
    with pytest.raises(FormulaImmutable):
        formula.delete()
    formula.status, formula.retired_at = FormulaStatus.RETIRED, timezone.now()
    formula.save()
    formula.refresh_from_db()
    formula.status = FormulaStatus.APPROVED
    with pytest.raises(FormulaImmutable):
        formula.save()
    # A row built with the primary key (never loaded) is still checked against the stored one.
    stale = Formula(pk=formula.pk, **{
        f.attname: getattr(formula, f.attname)
        for f in Formula._meta.concrete_fields if f.attname != "id"
    })  # fmt: skip
    stale.expression = "a*4"
    with pytest.raises(FormulaImmutable):
        stale.save()


def test_draft_can_be_edited_and_deleted() -> None:
    formula = make()
    formula.expression = "a*5"
    formula.save()
    formula.refresh_from_db()
    assert formula.expression == "a*5"
    assert formula.variables == ["a"]
    assert formula.label == "tests.model v1"
    formula.delete()
    assert not Formula.objects.filter(key="tests.model").exists()
