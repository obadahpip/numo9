"""O-03-T02 — DocumentRequestTemplate / TemplateItem / DocumentRequest / DocumentRequestItem
(practice 0010).

Acceptance: the migration applies cleanly. Also: the database refuses an unknown status, a
cancelled request without a reason, a not-applicable item without a reason, a rejected item
without a comment, a bad period / tax year, a duplicate number or source key; the item's label in
French falls back to English.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction

from numo9.practice.models import (
    DocumentRequest,
    DocumentRequestItem,
    DocumentRequestTemplate,
    DocumentRequestTemplateItem,
)
from numo9.tenancy.context import practice_context
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db


@pytest.fixture
def w() -> EngagementWorld:
    return EngagementWorld()


def _request(w: EngagementWorld, **fields: Any) -> DocumentRequest:
    values: dict[str, Any] = {
        "practice": w.firm,
        "organisation": w.maple,
        "number": f"REQ-{DocumentRequest._base_manager.count() + 1:04d}",
        "title": "Year-end 2026",
        **fields,
    }
    row = DocumentRequest(**values)
    row.save()
    return row


def _refused(make: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make()


def test_migration_creates_the_tables() -> None:
    tables = set(connection.introspection.table_names())
    assert {
        "practice_documentrequesttemplate",
        "practice_documentrequesttemplateitem",
        "practice_documentrequest",
        "practice_documentrequestitem",
    } <= tables


def test_template_request_and_items(w: EngagementWorld) -> None:
    template = DocumentRequestTemplate(practice=w.firm, name="Year-end", seed_key="year_end")
    template.save()
    DocumentRequestTemplateItem(
        practice=w.firm, template=template, label="T4 slips", label_fr="Feuillets T4", position=1
    ).save()
    with practice_context(w.firm):
        assert [i.label for i in template.items.all()] == ["T4 slips"]
    request = _request(w, template=template, tax_year=2026, period="2026-12")
    item = DocumentRequestItem(
        practice=w.firm, request=request, label="T4 slips", label_fr="Feuillets T4"
    )
    item.save()
    assert request.status == "draft" and item.status == "pending" and item.required
    assert item.label_in("fr-ca") == "Feuillets T4" and item.label_in("en-ca") == "T4 slips"
    item.label_fr = ""
    assert item.label_in("fr-ca") == "T4 slips"  # falls back to English
    # A second seeded template with the same key is refused.
    _refused(
        lambda: DocumentRequestTemplate(practice=w.firm, name="Again", seed_key="year_end").save()
    )


def test_database_rules(w: EngagementWorld) -> None:
    request = _request(w)
    _refused(lambda: _request(w, number=request.number))
    _request(w, source_key="engagement:1")
    _refused(lambda: _request(w, source_key="engagement:1"))
    _refused(lambda: _request(w, status="lost"))
    _refused(lambda: _request(w, status="cancelled"))
    _refused(lambda: _request(w, period="2026-13"))
    _refused(lambda: _request(w, tax_year=1800))
    _request(w, status="cancelled", cancelled_reason="Client left")

    def item(**fields: Any) -> None:
        DocumentRequestItem(practice=w.firm, request=request, label="Bank", **fields).save()

    _refused(lambda: item(status="na"))
    _refused(lambda: item(status="rejected"))
    _refused(lambda: item(status="lost"))
    item(status="na", na_reason="No bank account")
    item(status="rejected", review_comment="Page 2 missing")
    _refused(
        lambda: DocumentRequestTemplateItem(
            practice=w.firm,
            template=DocumentRequestTemplate.objects.for_practice(w.firm).create(
                practice=w.firm, name="X"
            ),
            label="X",
            due_offset_days=400,
        ).save()
    )


def test_clean_names_the_field(w: EngagementWorld) -> None:
    row = DocumentRequest(practice=w.firm, organisation=w.maple, number="REQ-9", title="X")
    row.period, row.tax_year = "26-12", 3000
    with pytest.raises(ValidationError) as caught:
        row.clean()
    codes = {k: [e.code for e in v] for k, v in caught.value.error_dict.items()}
    assert codes == {
        "period": ["practice.request.period"],
        "tax_year": ["practice.request.tax_year"],
    }
