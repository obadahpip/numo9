"""Block catalogue of the website CMS (Q-03-T01): one JSON Schema (2020-12) per block type.

A page's content is an ordered list of **typed blocks** — never free HTML for the layout:

    {"id": "hero-1", "type": "hero", "data": {"heading": "...", "primary_cta": {...}}}

- ``id`` — stable within the page (lower-case letters, digits, hyphens; 3–40 characters), so the
  revision diff and the website's anchors follow a block when blocks are reordered;
- ``type`` — one of ``BLOCK_TYPES``;
- ``data`` — the fields of that type, as ``schemas/<type>.schema.json`` defines them.

The schemas are plain JSON files so the website (TypeScript) can read the same contract: the
front-end renderer has one component per type and its tests fail when a type is missing. Shared
definitions (link, media reference, rich text, tone, product, icon) are in
``schemas/common.schema.json`` and referenced by ``$id``. Rich-text fields are the ones that
reference ``common#/$defs/rich_text``; they are sanitised on save (``sanitise.py``).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import Any

from referencing import Registry
from referencing.jsonschema import DRAFT202012

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"
BASE_URI = "https://schemas.numo9.ca/cms/"
COMMON_URI = f"{BASE_URI}common.schema.json"
RICH_TEXT_REF = f"{COMMON_URI}#/$defs/rich_text"
MEDIA_REF = f"{COMMON_URI}#/$defs/media"

#: Block types in the order the editor offers them.
BLOCK_TYPES: tuple[str, ...] = (
    "hero",
    "feature_grid",
    "product_highlight",
    "comparison",
    "pricing_embed",
    "faq",
    "cta",
    "rich_text",
    "image",
)
#: Most blocks on one page — a longer page is two pages.
MAX_BLOCKS = 40


def _load(name: str) -> dict[str, Any]:
    with (SCHEMA_DIR / f"{name}.schema.json").open(encoding="utf-8") as handle:
        loaded: dict[str, Any] = json.load(handle)
    return loaded


@cache
def common_schema() -> dict[str, Any]:
    return _load("common")


@cache
def block_schema(block_type: str) -> dict[str, Any]:
    """The JSON Schema of one block type (KeyError for an unknown type)."""
    if block_type not in BLOCK_TYPES:
        raise KeyError(block_type)
    return _load(block_type)


@cache
def registry() -> Registry[Any]:
    """Every schema by its ``$id``, so ``$ref`` to the common definitions resolves offline."""
    resources = [
        (schema["$id"], DRAFT202012.create_resource(schema))
        for schema in (common_schema(), *(block_schema(t) for t in BLOCK_TYPES))
    ]
    return Registry().with_resources(resources)


def _walk(node: Any, path: tuple[str, ...]) -> Iterator[tuple[tuple[str, ...], str]]:
    """(path inside ``data``, $ref) of every referenced definition; ``[]`` marks array items."""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str):
            yield path, ref
        for key, child in node.get("properties", {}).items():
            yield from _walk(child, (*path, key))
        if "items" in node:
            yield from _walk(node["items"], (*path, "[]"))


@cache
def field_paths(block_type: str, ref: str) -> tuple[tuple[str, ...], ...]:
    """Paths inside ``data`` whose value is the shared definition ``ref`` (rich text, media)."""
    data = block_schema(block_type)["properties"]["data"]
    return tuple(path for path, found in _walk(data, ()) if found == ref)


def rich_text_paths(block_type: str) -> tuple[tuple[str, ...], ...]:
    return field_paths(block_type, RICH_TEXT_REF)


def media_paths(block_type: str) -> tuple[tuple[str, ...], ...]:
    return field_paths(block_type, MEDIA_REF)


def catalogue() -> list[dict[str, Any]]:
    """Type, title and description of every block type (editor menu, docs)."""
    return [
        {
            "type": t,
            "title": block_schema(t)["title"],
            "description": block_schema(t)["description"],
        }
        for t in BLOCK_TYPES
    ]
