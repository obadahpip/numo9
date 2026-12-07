"""T-04-T07 — the public API reference page: generated from the views' scope and feature
declarations, the scope catalogue and the event catalogue, in step with the published OpenAPI
document (the contract tests run against the same document)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command

from numo9.public_api.events import EVENT_TYPES
from numo9.public_api.management.commands import public_api_docs as command
from numo9.public_api.openapi import public_schema
from numo9.public_api.scopes import SCOPES

pytestmark = pytest.mark.django_db

ROW = re.compile(r"^\| (GET|POST|PUT|PATCH|DELETE) \| `([^`]+)` \| ([^|]+) \| ([^|]+) \|", re.M)


def test_every_published_operation_is_documented_with_its_scope_and_feature() -> None:
    page = command.render()
    spec = public_schema()
    published = {
        (method.upper(), path)
        for path, item in spec["paths"].items()
        for method in item
        if method in command.METHODS
    }
    rows = {(m, p): (scope.strip(), feature.strip()) for m, p, scope, feature in ROW.findall(page)}
    assert set(rows) == published
    for (method, path), (scope, _feature) in rows.items():
        if path.endswith("/credential"):
            continue  # open to any valid credential
        assert scope.strip("`") in SCOPES, (method, path, scope)
    assert rows[("POST", "/api/public/v1/contacts")] == (
        "`accounting:write`",
        "`accounting.contacts.write`",
    )


def test_scopes_events_limits_and_idempotency_sections() -> None:
    page = command.render()
    for name in SCOPES:
        assert f"| `{name}` |" in page
    for name, event in EVENT_TYPES.items():
        assert (f"| `{name}` |" in page) is event.subscribable
    assert "| Per credential | 3,600 | 200 |" in page
    assert "| Per organisation | 6,000 | 300 |" in page
    assert "`Idempotency-Key: <your unique key>`" in page and "For 24 hours" in page
    assert "[openapi-public-v1.json](openapi-public-v1.json)" in page


def test_published_document_matches_the_code() -> None:
    committed = json.loads(command.SPEC.read_text(encoding="utf-8"))
    generated = json.loads(json.dumps(public_schema(), default=str))
    assert committed == generated


def test_check_passes_and_detects_drift(tmp_path: Path) -> None:
    call_command("public_api_docs", "--check")
    stale = tmp_path / "reference.md"
    stale.write_text("# old\n", encoding="utf-8")
    with pytest.raises(CommandError, match="out of date"):
        call_command("public_api_docs", "--check", "--output", str(stale))


def test_redoc_page_loads_the_published_document() -> None:
    page = (command.DOCS / "redoc.md").read_text(encoding="utf-8")
    assert 'Redoc.init("../openapi-public-v1.json"' in page
    assert 'integrity="sha384-' in page and "redoc@2.5.4" in page
