"""L-03-T02 — SheetTemplate + TemplateVersion (scope practice / organisation / built-in).

Acceptance: a published version is immutable (model and database). Also: exactly one owner per
scope, unique built-in keys, version numbering, content validation, drafts can change and be
deleted, the latest published version is current, and an organisation sees built-in, its serving
practices' and its own templates — never another organisation's or practice's.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, transaction

from numo9.sheets.models import (
    SheetTemplate,
    TemplateVersion,
    TemplateVersionImmutable,
)
from numo9.sheets.templates import available_templates, new_version, publish
from numo9.tenancy.models import Organisation, Practice, PracticeAssignment

pytestmark = pytest.mark.django_db

CONTENT = {"tabs": [{"name": "Lead", "cells": {"A1": "Account", "B2": {"f": "=1+1"}}}]}


def template(**fields: Any) -> SheetTemplate:
    row = SheetTemplate(**{"name": "Lead schedule", "scope": "builtin", "key": "lead", **fields})
    row.save()
    return row


def test_one_owner_per_scope() -> None:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    practice = Practice.objects.create(name="North Star CPA")
    template(key="lead")
    template(scope="practice", key="", practice=practice)
    template(scope="organisation", key="", organisation=org)
    bad: list[dict[str, Any]] = [
        {"scope": "builtin", "key": "x", "organisation": org},
        {"scope": "builtin", "key": ""},
        {"scope": "practice", "key": "", "organisation": org},
        {"scope": "organisation", "key": "", "practice": practice},
        {"scope": "organisation", "key": "", "organisation": org, "practice": practice},
    ]
    for fields in bad:
        with pytest.raises(IntegrityError), transaction.atomic():
            template(**fields)
    with pytest.raises(IntegrityError), transaction.atomic():
        template(key="lead")  # built-in keys are unique


def test_versions_number_up_and_a_published_one_is_immutable() -> None:
    lead = template()
    first = new_version(lead, CONTENT)
    second = new_version(lead, CONTENT, notes="Adds the opening column")
    assert (first.number, second.number) == (1, 2)
    first.notes = "draft change"
    first.save()  # a draft can change
    assert lead.current is None
    publish(first)
    assert lead.current == first
    publish(second)
    assert lead.current == second

    first.refresh_from_db()
    first.notes = "sneaky"
    with pytest.raises(TemplateVersionImmutable):
        first.save()
    with pytest.raises(TemplateVersionImmutable):
        first.delete()
    with pytest.raises(TemplateVersionImmutable):
        publish(first)
    # the database refuses too (raw SQL / bulk update)
    with pytest.raises(DatabaseError), transaction.atomic():
        TemplateVersion.objects.filter(pk=first.pk).update(notes="bulk")
    with pytest.raises(DatabaseError), transaction.atomic():
        TemplateVersion.objects.filter(pk=first.pk).delete()
    first.refresh_from_db()
    assert first.notes == "draft change"
    draft = new_version(lead, CONTENT)
    draft.delete()  # a draft can go


def test_content_is_validated() -> None:
    lead = template()
    contents: list[dict[str, Any]] = [
        {},
        {"tabs": []},
        {"tabs": [{"name": "A:B", "cells": {}}]},
        {"tabs": [{"name": "Lead", "cells": {}}, {"name": "lead", "cells": {}}]},
        {"tabs": [{"name": "Lead", "cells": {"ZZZZ1": 1}}]},
    ]
    for content in contents:
        with pytest.raises(ValidationError):
            new_version(lead, content)


def test_an_organisation_sees_builtin_its_practices_and_its_own_templates() -> None:
    org = Organisation.objects.create(name="Maple Bakery Inc.")
    other = Organisation.objects.create(name="Birch Garage")
    serving = Practice.objects.create(name="North Star CPA")
    stranger = Practice.objects.create(name="Elsewhere LLP")
    PracticeAssignment.objects.create(practice=serving, organisation=org)
    rows = {
        "builtin": template(key="lead"),
        "serving": template(scope="practice", key="", practice=serving, name="Accruals"),
        "stranger": template(scope="practice", key="", practice=stranger, name="Theirs"),
        "own": template(scope="organisation", key="", organisation=org, name="Our rec"),
        "other": template(scope="organisation", key="", organisation=other, name="Not ours"),
        "unpublished": template(scope="organisation", key="", organisation=org, name="WIP"),
    }
    for key, row in rows.items():
        version = new_version(row, CONTENT)
        if key != "unpublished":
            publish(version)
    names = sorted(t.name for t, _ in available_templates(org))
    assert names == ["Accruals", "Lead schedule", "Our rec"]
