"""N-12-T03 — the figures of an edition: federal / provincial brackets, provincial, statutory,
claim-code and federal constants keyed by edition.

Acceptance: the migration applies; the FK cascades on a draft's delete only. Also: figures are
frozen once the edition is validated (save, delete, queryset update / delete), database checks
(rate fraction, upper above lower, provinces only, claim codes 0–10, uniqueness).
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.payroll.models import (
    FIGURE_MODELS,
    ClaimCode,
    EditionStatus,
    FederalBracket,
    MiscConstant,
    PayrollEdition,
    PayrollError,
    ProvincialBracket,
    ProvincialConstant,
    StatutoryConstant,
)
from tests.payroll_helpers import make_edition

pytestmark = pytest.mark.django_db


def fill(edition: PayrollEdition) -> None:
    FederalBracket(
        edition=edition,
        lower=Decimal("0"),
        upper=Decimal("100"),
        rate=Decimal("0.14"),
        constant=Decimal("0"),
    ).save()
    ProvincialBracket(
        edition=edition,
        jurisdiction="ON",
        lower=Decimal("0"),
        rate=Decimal("0.0505"),
        constant=Decimal("0"),
    ).save()
    ProvincialConstant(edition=edition, jurisdiction="ON", code="bpa", value=Decimal("1")).save()
    StatutoryConstant(edition=edition, plan="CPP", code="rate", value=Decimal("0.0595")).save()
    MiscConstant(edition=edition, code="cea", value=Decimal("1")).save()
    ClaimCode(
        edition=edition, jurisdiction="FED", code=1, claim_from=Decimal("0"), tc=Decimal("1")
    ).save()


def counts(edition: PayrollEdition) -> list[int]:
    return [m.objects.filter(edition=edition).count() for m in FIGURE_MODELS]


def test_migration_created_the_tables() -> None:
    tables = set(connection.introspection.table_names())
    assert {m._meta.db_table for m in FIGURE_MODELS} <= tables


def test_deleting_a_draft_cascades_to_its_figures() -> None:
    edition = make_edition()
    fill(edition)
    assert counts(edition) == [1] * 6
    pk = edition.pk
    edition.delete()
    assert [m.objects.filter(edition_id=pk).count() for m in FIGURE_MODELS] == [0] * 6


def test_figures_of_a_validated_edition_are_frozen() -> None:
    edition = make_edition()
    fill(edition)
    edition.transition(EditionStatus.VALIDATED)
    edition.save()
    row = StatutoryConstant.objects.get(edition=edition)
    row.value = Decimal("0.06")
    with pytest.raises(PayrollError) as caught:
        row.save()
    assert caught.value.error_dict["edition"][0].code == "payroll.edition.figures_frozen"
    with pytest.raises(PayrollError):
        row.delete()
    with pytest.raises(PayrollError):
        StatutoryConstant.objects.filter(edition=edition).update(value=Decimal("1"))
    with pytest.raises(PayrollError):
        FederalBracket.objects.filter(edition=edition).delete()
    with pytest.raises(PayrollError):
        MiscConstant(edition=edition, code="bpaf_max", value=Decimal("1")).save()
    with pytest.raises(PayrollError):
        edition.delete()
    assert counts(edition) == [1] * 6
    # reopened as a draft, the figures can change again
    edition.transition(EditionStatus.DRAFT)
    edition.save()
    row.save()


@pytest.mark.parametrize(
    "build",
    [
        lambda e: FederalBracket(edition=e, lower=0, upper=10, rate=Decimal("1.5"), constant=0),
        lambda e: FederalBracket(edition=e, lower=10, upper=5, rate=Decimal("0.1"), constant=0),
        lambda e: FederalBracket(edition=e, lower=-1, rate=Decimal("0.1"), constant=0),
        lambda e: ProvincialBracket(edition=e, jurisdiction="FED", lower=0, rate=0, constant=0),
        lambda e: ProvincialConstant(edition=e, jurisdiction="FED", code="bpa", value=1),
        lambda e: StatutoryConstant(edition=e, plan="XX", code="rate", value=1),
        lambda e: StatutoryConstant(edition=e, plan="CPP", code="rate", value=-1),
        lambda e: ClaimCode(edition=e, jurisdiction="ON", code=11, claim_from=0, tc=0),
    ],
)
def test_database_checks(build: object) -> None:
    edition = make_edition()
    row = build(edition)  # type: ignore[operator]
    with transaction.atomic(), pytest.raises(IntegrityError):
        type(row).objects.bulk_create([row])


def test_rows_are_unique_per_edition() -> None:
    edition = make_edition()
    fill(edition)
    with transaction.atomic(), pytest.raises(IntegrityError):
        StatutoryConstant.objects.bulk_create(
            [StatutoryConstant(edition=edition, plan="CPP", code="rate", value=Decimal("1"))]
        )
    other = make_edition(name="Other")
    StatutoryConstant(edition=other, plan="CPP", code="rate", value=Decimal("1")).save()


def test_related_names() -> None:
    edition = make_edition()
    fill(edition)
    assert edition.federalbrackets.count() == 1
    assert edition.provincialbrackets.count() == 1
    assert edition.statutoryconstants.count() == 1
    assert edition.claimcodes.count() == 1
