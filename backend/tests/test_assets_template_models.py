"""I-04-T02: DepreciationTemplate / TemplateVersion / TemplateRow — one owner per template, one
published version per template and tax year, a published version immutable (save raises)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.assets.models import (
    DepreciationTemplate,
    TemplateRow,
    TemplateScope,
    TemplateStatus,
    TemplateVersion,
)
from numo9.assets.template_models import TemplateImmutable
from numo9.tenancy.models import Organisation, Practice

from .template_helpers import template_for, version

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def test_a_template_has_exactly_one_owner_matching_its_scope(org: Organisation) -> None:
    practice = Practice.objects.create(name="North Star CPA")
    for bad in (
        {"scope": TemplateScope.ORGANISATION},
        {"scope": TemplateScope.ORGANISATION, "practice": practice},
        {"scope": TemplateScope.PRACTICE, "organisation": org},
        {"scope": TemplateScope.ORGANISATION, "organisation": org, "practice": practice},
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            DepreciationTemplate.objects.create(**bad)
    template_for(org)
    template_for(practice)
    with pytest.raises(IntegrityError), transaction.atomic():
        DepreciationTemplate.objects.create(scope=TemplateScope.ORGANISATION, organisation=org)


def test_published_version_is_immutable(org: Organisation) -> None:
    published = version(org, published=True)
    published.tax_year = 2027
    with pytest.raises(TemplateImmutable):
        published.save()
    published.refresh_from_db()
    published.example = {**published.example, "cost": "1.00"}
    with pytest.raises(TemplateImmutable):
        published.save()
    published.refresh_from_db()
    published.status = TemplateStatus.DRAFT
    with pytest.raises(TemplateImmutable):
        published.save()
    published.refresh_from_db()
    with pytest.raises(TemplateImmutable):
        published.delete()
    row = published.rows.get(category="furniture")
    row.rate = Decimal("30")
    with pytest.raises(TemplateImmutable):
        row.save()
    with pytest.raises(TemplateImmutable):
        row.delete()
    with pytest.raises(TemplateImmutable):
        TemplateRow.objects.create(
            version=published, category="vehicles", book_method="db", rate=30, cca_class_no="10"
        )
    published.refresh_from_db()
    assert published.tax_year == 2026 and published.rows.get(category="furniture").rate == 20


def test_published_becomes_superseded_only(org: Organisation) -> None:
    published = version(org, published=True)
    published.status = TemplateStatus.SUPERSEDED
    published.superseded_at = timezone.now()
    published.save()
    published.refresh_from_db()
    assert published.status == TemplateStatus.SUPERSEDED
    published.status = TemplateStatus.PUBLISHED
    with pytest.raises(TemplateImmutable):
        published.save()
    published.refresh_from_db()
    published.superseded_at = timezone.now()
    with pytest.raises(TemplateImmutable):
        published.save()


def test_draft_is_editable_and_deletable(org: Organisation) -> None:
    draft = version(org)
    draft.tax_year = 2027
    draft.save()
    row = draft.rows.get(category="furniture")
    row.rate = Decimal("30")
    row.save()
    row.delete()
    draft.delete()
    assert not TemplateVersion.objects.filter(pk=draft.pk).exists()


def test_one_published_version_per_template_and_tax_year(org: Organisation) -> None:
    version(org, 2026, published=True)
    version(org, 2027, published=True)
    version(org, 2026)  # drafts are free
    with pytest.raises(IntegrityError), transaction.atomic():
        version(org, 2026, published=True)


def test_database_rules_of_rows_and_versions(org: Organisation) -> None:
    draft = version(org, rows=())
    for bad in (
        {"category": "a", "book_method": "db", "rate": None, "cca_class_no": "8"},
        {"category": "b", "book_method": "db", "rate": 101, "cca_class_no": "8"},
        {"category": "c", "book_method": "sl", "life_months": None, "cca_class_no": "8"},
        {"category": "d", "book_method": "sl", "rate": 20, "life_months": 60, "cca_class_no": "8"},
        {"category": "e", "book_method": "db", "rate": 20, "cca_class_no": "eight"},
        {
            "category": "f",
            "book_method": "db",
            "rate": 20,
            "cca_class_no": "8",
            "residual_pct": 100,
        },
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            TemplateRow.objects.create(version=draft, **bad)
    TemplateRow.objects.create(
        version=draft, category="Furniture", book_method="db", rate=20, cca_class_no="8"
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        TemplateRow.objects.create(
            version=draft, category="furniture", book_method="db", rate=20, cca_class_no="8"
        )
    with pytest.raises(IntegrityError), transaction.atomic():
        TemplateVersion.objects.filter(pk=draft.pk).update(tax_year=1999)
    with pytest.raises(IntegrityError), transaction.atomic():
        TemplateVersion.objects.filter(pk=draft.pk).update(status=TemplateStatus.PUBLISHED)
