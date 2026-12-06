"""Block validation service of the website CMS (Q-03-T03).

``clean_blocks(blocks)`` is the one gate every page content passes before it is stored (the
editor, rollback, ``cms_import``): it returns the blocks ready to save — rich-text fields
sanitised (``sanitise.py``) — or raises ``ContentInvalid`` listing **every** problem found, each
with the block's position and id, the field path and a plain-language message:

    {"block": 2, "block_id": "hero-1", "type": "hero", "field": "primary_cta.href",
     "code": "cms.block.bad_link", "message": "Use a site path (/pricing), an https:// …"}

Checks, in order: the blocks are a list of at most ``MAX_BLOCKS``; each is an object of a known
type; it matches its JSON Schema (``blocks.py``; unknown fields, missing fields, lengths, link
schemes, choices…); block ids are unique in the page; a comparison row has one value per column;
every referenced image exists in the media library and is not archived. Nothing is stored when
anything fails — editors never break the layout with a half-valid block.
"""

from __future__ import annotations

import copy
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from functools import cache
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from numo9.i18n.errors import ErrorMessage

from . import blocks, errors
from .sanitise import sanitise_html


@dataclass(frozen=True)
class Problem:
    block: int | None  # 1-based position in the page; None for the whole list
    block_id: str
    type: str
    field: str  # dotted path inside ``data`` ("items.2.title"), "" for the block itself
    code: str
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "block": self.block,
            "block_id": self.block_id,
            "type": self.type,
            "field": self.field,
            "code": self.code,
            "message": self.message,
        }


@dataclass
class ContentInvalid(Exception):
    problems: list[Problem] = field(default_factory=list)

    def __str__(self) -> str:
        return "; ".join(
            f"block {p.block} {p.field}: {p.message}" if p.block else p.message
            for p in self.problems
        )

    def as_list(self) -> list[dict[str, Any]]:
        return [p.as_dict() for p in self.problems]


@cache
def _validator(block_type: str) -> Draft202012Validator:
    return Draft202012Validator(blocks.block_schema(block_type), registry=blocks.registry())


def _dotted(parts: Iterable[Any]) -> str:
    return ".".join(str(p + 1) if isinstance(p, int) else str(p) for p in parts)


def _label(path: str) -> str:
    return path.rsplit(".", 1)[-1].replace("_", " ") if path else "value"


def _message(error: ValidationError) -> tuple[ErrorMessage, dict[str, Any], str]:
    """(catalogue message, parameters, field path inside data) for one schema error."""
    path = list(error.absolute_path)
    if path[:1] == ["data"]:
        path = path[1:]
    where = _dotted(path)
    kind, value = error.validator, error.validator_value
    if kind == "required":
        missing = str(error.message).split("'")[1] if "'" in str(error.message) else ""
        full = f"{where}.{missing}" if where else missing
        return errors.REQUIRED, {"field": missing.replace("_", " ")}, full
    if kind == "additionalProperties":
        known = set(error.schema.get("properties", {}))
        extra = sorted(set(error.instance) - known) if isinstance(error.instance, dict) else []
        name = extra[0] if extra else ""
        return errors.UNKNOWN_FIELD, {"field": name}, f"{where}.{name}" if where else name
    if kind == "maxLength":
        return errors.TOO_LONG, {"max": value}, where
    if kind == "minLength" or (kind == "pattern" and value == "\\S"):
        return errors.TOO_SHORT, {}, where
    if kind == "pattern" and "https://" in str(value):
        return errors.BAD_LINK, {}, where
    if kind == "pattern":
        return errors.BAD_FORMAT, {}, where
    if kind in ("enum", "const"):
        choices = value if isinstance(value, list) else [value]
        return errors.BAD_CHOICE, {"choices": ", ".join(str(c) for c in choices)}, where
    if kind == "minItems":
        return errors.TOO_FEW_ITEMS, {"min": value}, where
    if kind == "maxItems":
        return errors.TOO_MANY_ITEMS, {"max": value}, where
    if kind in ("type", "oneOf", "format"):
        return errors.WRONG_KIND, {}, where
    return errors.INVALID, {"detail": str(error.message)[:200]}, where


def _problem(
    error: ErrorMessage, *, block: int | None, block_id: str = "", type: str = "", **params: Any
) -> Problem:
    path = str(params.pop("field_path", ""))
    return Problem(block, block_id, type, path, error.code, error.text(**params))


def _values_at(data: Any, path: tuple[str, ...]) -> Iterator[tuple[Any, list[Any]]]:
    """(container, key) pairs of every value at ``path`` (``[]`` walks array items)."""
    if not path or not isinstance(data, dict | list):
        return
    head, rest = path[0], path[1:]
    if head == "[]":
        if isinstance(data, list):
            for item in data:
                yield from _values_at(item, rest)
        return
    if not isinstance(data, dict) or head not in data:
        return
    if rest:
        yield from _values_at(data[head], rest)
    else:
        yield data, [head]


def _schema_problems(position: int, block: dict[str, Any]) -> list[Problem]:
    block_type, block_id = str(block.get("type")), str(block.get("id", ""))
    found: list[Problem] = []
    for error in sorted(_validator(block_type).iter_errors(block), key=lambda e: e.json_path):
        message, params, where = _message(error)
        if list(error.absolute_path)[:1] == ["id"]:
            where, message, params = "id", errors.BAD_FORMAT, {}
        problem = _problem(
            message, block=position, block_id=block_id, type=block_type, field_path=where, **params
        )
        if not any((p.field, p.code) == (problem.field, problem.code) for p in found):
            found.append(problem)  # minLength and the "not blank" pattern say the same thing
    return found


def _comparison_problems(position: int, block: dict[str, Any]) -> list[Problem]:
    data = block["data"]
    columns = len(data["columns"])
    return [
        _problem(
            errors.COLUMNS_MISMATCH,
            block=position,
            block_id=block["id"],
            type="comparison",
            field_path=f"rows.{n}.values",
            row=row["label"],
            count=len(row["values"]),
            columns=columns,
        )
        for n, row in enumerate(data["rows"], start=1)
        if len(row["values"]) != columns
    ]


def media_ids(cleaned: list[dict[str, Any]]) -> set[str]:
    """Public ids of every media asset the blocks reference."""
    found: set[str] = set()
    for block in cleaned:
        for path in blocks.media_paths(block["type"]):
            for container, key in _values_at(block["data"], path):
                found.add(str(container[key[0]]))
    return found


def _media_problems(cleaned: list[dict[str, Any]]) -> list[Problem]:
    from .models import MediaAsset

    wanted = media_ids(cleaned)
    if not wanted:
        return []
    present = {
        str(pk)
        for pk in MediaAsset.objects.filter(
            public_id__in=wanted, archived_at__isnull=True
        ).values_list("public_id", flat=True)
    }
    found = []
    for position, block in enumerate(cleaned, start=1):
        for path in blocks.media_paths(block["type"]):
            for container, key in _values_at(block["data"], path):
                if str(container[key[0]]) not in present:
                    where = ".".join(p for p in path if p != "[]")
                    found.append(
                        _problem(
                            errors.MEDIA_NOT_FOUND,
                            block=position,
                            block_id=block["id"],
                            type=block["type"],
                            field_path=where,
                        )
                    )
    return found


def sanitise_block(block: dict[str, Any]) -> dict[str, Any]:
    """A copy of a (schema-valid) block with its rich-text fields sanitised."""
    cleaned = copy.deepcopy(block)
    for path in blocks.rich_text_paths(cleaned["type"]):
        for container, key in _values_at(cleaned["data"], path):
            container[key[0]] = sanitise_html(str(container[key[0]]))
    return cleaned


def clean_blocks(value: Any, *, check_media: bool = True) -> list[dict[str, Any]]:
    """The blocks ready to store (rich text sanitised), or ``ContentInvalid`` with every problem."""
    if not isinstance(value, list):
        raise ContentInvalid([_problem(errors.NOT_A_LIST, block=None)])
    if len(value) > blocks.MAX_BLOCKS:
        raise ContentInvalid([_problem(errors.TOO_MANY, block=None, max=blocks.MAX_BLOCKS)])
    problems: list[Problem] = []
    seen: set[str] = set()
    for position, block in enumerate(value, start=1):
        block_type = block.get("type") if isinstance(block, dict) else None
        if block_type not in blocks.BLOCK_TYPES:
            problems.append(
                Problem(
                    position,
                    str(block.get("id", "")) if isinstance(block, dict) else "",
                    str(block_type or ""),
                    "type",
                    errors.UNKNOWN_TYPE.code,
                    errors.UNKNOWN_TYPE.text(
                        type=str(block_type), types=", ".join(blocks.BLOCK_TYPES)
                    ),
                )
            )
            continue
        found = _schema_problems(position, block)
        problems.extend(found)
        if not found and block_type == "comparison":
            problems.extend(_comparison_problems(position, block))
        block_id = block.get("id")
        if isinstance(block_id, str):
            if block_id in seen:
                problems.append(
                    _problem(
                        errors.DUPLICATE_ID,
                        block=position,
                        block_id=block_id,
                        type=str(block_type),
                        field_path="id",
                        id=block_id,
                    )
                )
            seen.add(block_id)
    if problems:
        raise ContentInvalid(problems)
    cleaned = [sanitise_block(block) for block in value]
    if check_media:
        missing = _media_problems(cleaned)
        if missing:
            raise ContentInvalid(missing)
    return cleaned
