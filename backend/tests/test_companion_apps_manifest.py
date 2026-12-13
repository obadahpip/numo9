"""W-02-T02 — the companion-app manifest JSON Schema and its validator.

Acceptance: a valid sample passes; publisher ≠ ``numo9`` is rejected ("Only Numo9-owned apps can
be registered"); every problem names its field and a stable code."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from jsonschema import Draft202012Validator

from numo9.companion_apps import manifest as m
from tests.companion_app_helpers import manifest


def codes(data: object) -> dict[str, str]:
    return {p.field: p.code for p in m.validate(data)}


def test_schema_is_a_valid_json_schema() -> None:
    Draft202012Validator.check_schema(m.schema())


def test_valid_sample_passes_and_parses() -> None:
    data = manifest()
    assert m.validate(data) == []
    parsed = m.parse(json.dumps(data))
    assert parsed.key == "bank" and parsed.publisher == "numo9"
    assert parsed.name == {"en": "Numo9 Bank", "fr": "Numo9 Banque"}
    assert parsed.scopes == ("accounting:read", "bank_statements:write")
    assert parsed.addon_price_monthly == Decimal("0.00")
    assert parsed.included_in_founding is True
    assert parsed.events == ()


@pytest.mark.parametrize("publisher", ["acme", "Numo9", "", "numo9 "])
def test_third_party_publisher_is_rejected(publisher: str) -> None:
    problems = m.validate(manifest(publisher=publisher))
    assert problems[0].field == "publisher"
    assert problems[0].code == m.THIRD_PARTY
    assert problems[0].message == "Only Numo9-owned apps can be registered."
    with pytest.raises(m.ManifestInvalid) as raised:
        m.parse(manifest(publisher=publisher))
    assert raised.value.as_list()[0]["code"] == m.THIRD_PARTY


def test_missing_publisher_is_required() -> None:
    data = manifest()
    del data["publisher"]
    assert codes(data) == {"publisher": m.REQUIRED}


def test_french_texts_are_required() -> None:
    data = manifest()
    data["name"] = {"en": "Numo9 Bank"}
    data["description"] = {"en": "x", "fr": ""}
    found = codes(data)
    assert found["name.fr"] == m.REQUIRED
    assert found["description.fr"] == m.INVALID


@pytest.mark.parametrize(
    ("change", "path"),
    [
        ({"key": "Bank!"}, "key"),
        ({"version": "1.0"}, "version"),
        ({"scopes": "accounting:read"}, "scopes"),
        ({"scopes": ["accounting:read", "accounting:read"]}, "scopes"),
        ({"redirect_uris": ["http://insecure.example.ca/cb"]}, "redirect_uris.1"),
        ({"webhooks": [{"url": "https://hooks.numo9.ca/bank", "events": []}]}, "webhooks.1.events"),
        ({"status": "published"}, "status"),
        ({"addon_price_monthly": "4.5"}, "addon_price_monthly"),
        ({"icon": "Bank Icon"}, "icon"),
        ({"rating": 5}, ""),
    ],
)
def test_structural_problems_name_the_field(change: dict[str, object], path: str) -> None:
    assert path in codes(manifest(**change))


def test_product_must_be_app_key() -> None:
    assert codes(manifest(product_key="app.commerce")) == {"product_key": m.PRODUCT_MISMATCH}


@pytest.mark.parametrize("data", ["not json", b"[1, 2]", 42, None])
def test_not_an_object(data: object) -> None:
    assert codes(data) == {"": m.NOT_AN_OBJECT}


def test_every_problem_is_reported_at_once() -> None:
    data = manifest(publisher="acme", version="x", icon="")
    assert {"publisher", "version", "icon"} <= set(codes(data))
