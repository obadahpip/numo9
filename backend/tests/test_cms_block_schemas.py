"""Q-03-T01 — the CMS content model: one JSON Schema (2020-12) per block type.

Acceptance (schema reviewed): every block schema is a valid JSON Schema, its file name, ``$id``
and ``type`` constant agree, the shared definitions resolve offline, the example of each type
validates, and the rich-text / media fields are discoverable from the schema (the sanitiser and
the media checks rely on them).
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from numo9.website_cms import blocks

EACH = pytest.mark.parametrize("block_type", blocks.BLOCK_TYPES)


def _validator(block_type: str) -> Draft202012Validator:
    return Draft202012Validator(blocks.block_schema(block_type), registry=blocks.registry())


@EACH
def test_schema_is_valid_and_named_after_its_type(block_type: str) -> None:
    schema = blocks.block_schema(block_type)
    Draft202012Validator.check_schema(schema)
    assert schema["$id"] == f"{blocks.BASE_URI}{block_type}.schema.json"
    assert schema["properties"]["type"] == {"const": block_type}
    assert schema["required"] == ["id", "type", "data"]
    assert schema["additionalProperties"] is False
    assert schema["properties"]["data"]["additionalProperties"] is False
    assert schema["title"] and schema["description"]


@EACH
def test_example_validates(block_type: str) -> None:
    examples = blocks.block_schema(block_type)["examples"]
    assert examples
    for example in examples:
        assert list(_validator(block_type).iter_errors(example)) == []


@EACH
def test_unknown_field_and_wrong_type_are_rejected(block_type: str) -> None:
    example = json.loads(json.dumps(blocks.block_schema(block_type)["examples"][0]))
    example["data"]["surprise"] = "<script>alert(1)</script>"
    assert not _validator(block_type).is_valid(example)
    example = json.loads(json.dumps(blocks.block_schema(block_type)["examples"][0]))
    other = next(t for t in blocks.BLOCK_TYPES if t != block_type)
    example["type"] = other
    assert not _validator(block_type).is_valid(example)


def test_common_definitions_and_field_paths() -> None:
    Draft202012Validator.check_schema(blocks.common_schema())
    assert set(blocks.common_schema()["$defs"]) >= {"link", "href", "media", "rich_text", "tone"}
    assert blocks.rich_text_paths("rich_text") == (("html",),)
    assert blocks.rich_text_paths("faq") == (("items", "[]", "answer"),)
    assert blocks.rich_text_paths("hero") == ()
    assert blocks.media_paths("hero") == (("image",),)
    assert blocks.media_paths("image") == (("media",),)
    assert blocks.media_paths("product_highlight") == (("image",),)
    assert [b["type"] for b in blocks.catalogue()] == list(blocks.BLOCK_TYPES)
    assert len(blocks.BLOCK_TYPES) == 9


def test_links_refuse_script_and_plain_http() -> None:
    hero = json.loads(json.dumps(blocks.block_schema("hero")["examples"][0]))
    validator = _validator("hero")
    for bad in ("javascript:alert(1)", "http://example.com", "data:text/html,x", " /pricing"):
        hero["data"]["primary_cta"]["href"] = bad
        assert not validator.is_valid(hero), bad
    for good in ("/pricing", "https://numo9.ca/fr", "mailto:hello@numo9.ca", "#faq"):
        hero["data"]["primary_cta"]["href"] = good
        assert validator.is_valid(hero), good


def test_faq_topic_source_needs_a_topic() -> None:
    validator = _validator("faq")
    block: dict[str, Any] = {"id": "faq-1", "type": "faq", "data": {"source": "topic"}}
    assert not validator.is_valid(block)
    block["data"]["topic"] = "pricing"
    assert validator.is_valid(block)
    assert not validator.is_valid({"id": "faq-2", "type": "faq", "data": {"source": "inline"}})
