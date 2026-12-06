"""Block forms of the page editor (Q-03-T04): Django form fields generated from the block schemas.

Each block on the editor screen is a small form whose fields come from the type's JSON Schema
(``blocks.py``) — editors fill typed fields, never raw JSON:

- short text, links' address → one-line input; plain text → text area; rich text → a larger text
  area (HTML, sanitised on save);
- a link → two inputs, its label and its address;
- an image → a choice of the media library's images (with their alt text);
- a choice (tone, product, icon, columns, interval) → a select; a yes/no setting → a checkbox;
- a list of short texts (bullets) → one per line;
- a list of items (feature grid items, comparison columns and rows, inline FAQ) → one item per
  line, cells separated by ``|`` in the order the help text gives (e.g. ``title | text | icon |
  link label | link address``); yes / no cells accept yes, no, oui, non.

Fields are all optional at the form level: the block validation service (``validation.py``)
decides what is missing or wrong and its problems are shown at the block and field they concern,
so the editor and ``cms_import`` share exactly the same rules.

Block form field names: ``b<n>-type``, ``b<n>-id``, ``b<n>-<field>`` (link: ``<field>__label`` /
``<field>__href``), ``b<n>-delete``; the order on screen is the order saved.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from functools import cache
from typing import Any

from django import forms
from django.utils.translation import gettext_lazy as _

from . import blocks

CELL_SEPARATOR = "|"
_YES = {"yes", "y", "oui", "o", "true", "1", "✓", "x"}
_NO = {"no", "n", "non", "false", "0", "✗", "-"}


@dataclass(frozen=True)
class Column:
    name: str  # item property ("title"; "link" for both link cells; "values" for the rest)
    kind: str  # text, bool, link_label, link_href, rest
    label: str


@dataclass(frozen=True)
class FieldSpec:
    name: str
    kind: str  # text, textarea, richtext, link, media, choice, int_choice, bool, lines, rows
    label: str
    required: bool
    max_length: int | None = None
    choices: tuple[Any, ...] = ()
    columns: tuple[Column, ...] = field(default_factory=tuple)


def _common(ref: str) -> tuple[str, dict[str, Any]]:
    name = ref.rsplit("/", 1)[-1]
    definition: dict[str, Any] = blocks.common_schema()["$defs"][name]
    return name, definition


def _title(name: str) -> str:
    return name.replace("_", " ").capitalize()


def _item_columns(item: dict[str, Any]) -> tuple[Column, ...]:
    columns: list[Column] = []
    for name, prop in item.get("properties", {}).items():
        ref = prop.get("$ref")
        if ref and _common(ref)[0] == "link":
            columns += [
                Column(name, "link_label", f"{_title(name)} label"),
                Column(name, "link_href", f"{_title(name)} address"),
            ]
        elif prop.get("type") == "array":
            columns.append(Column(name, "rest", f"{_title(name)}…"))
        elif prop.get("type") == "boolean":
            columns.append(Column(name, "bool", f"{_title(name)} (yes/no)"))
        else:
            columns.append(Column(name, "text", _title(name)))
    return tuple(columns)


def _spec(name: str, prop: dict[str, Any], required: bool) -> FieldSpec:
    label = _title(name)
    ref = prop.get("$ref")
    if ref:
        common, definition = _common(ref)
        if common == "link":
            return FieldSpec(name, "link", label, required)
        if common == "media":
            return FieldSpec(name, "media", label, required)
        if common == "rich_text":
            return FieldSpec(name, "richtext", label, required, definition.get("maxLength"))
        if common == "plain_text":
            return FieldSpec(name, "textarea", label, required, definition.get("maxLength"))
        if "enum" in definition:
            return FieldSpec(name, "choice", label, required, choices=tuple(definition["enum"]))
        return FieldSpec(name, "text", label, required, definition.get("maxLength"))
    kind = prop.get("type")
    if "enum" in prop:
        choice = "int_choice" if kind == "integer" else "choice"
        return FieldSpec(name, choice, label, required, choices=tuple(prop["enum"]))
    if kind == "boolean":
        return FieldSpec(name, "bool", label, required)
    if kind == "array":
        items = prop.get("items", {})
        if items.get("type") == "object":
            return FieldSpec(name, "rows", label, required, columns=_item_columns(items))
        return FieldSpec(name, "lines", label, required)
    length = prop.get("maxLength")
    widget = "textarea" if length and length > 120 else "text"
    return FieldSpec(name, widget, label, required, length)


@cache
def field_specs(block_type: str) -> tuple[FieldSpec, ...]:
    data = blocks.block_schema(block_type)["properties"]["data"]
    required = set(data.get("required", []))
    return tuple(_spec(n, p, n in required) for n, p in data["properties"].items())


def defaults(block_type: str) -> dict[str, Any]:
    """Data of a new block: the schema defaults (tone light, 3 columns…)."""
    data = blocks.block_schema(block_type)["properties"]["data"]["properties"]
    found: dict[str, Any] = {}
    for name, prop in data.items():
        if "default" in prop:
            found[name] = prop["default"]
    return found


def new_block_id(block_type: str, taken: set[str]) -> str:
    stem = block_type.replace("_", "-")
    for n in range(1, 1000):
        candidate = f"{stem}-{n}"
        if candidate not in taken:
            return candidate
    return f"{stem}-{uuid.uuid4().hex[:8]}"


# ---- cells of list items ---------------------------------------------------------------------


def _cell(value: Any) -> str:
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return str(value).replace("\n", " ")


def encode_rows(spec: FieldSpec, items: list[dict[str, Any]]) -> str:
    lines = []
    for item in items or []:
        cells: list[str] = []
        for column in spec.columns:
            value = item.get(column.name)
            if column.kind == "link_label":
                cells.append(_cell((value or {}).get("label", "")))
            elif column.kind == "link_href":
                cells.append(_cell((value or {}).get("href", "")))
            elif column.kind == "rest":
                cells.extend(_cell(v) for v in value or [])
            elif column.kind == "bool":
                cells.append("yes" if value else "")
            else:
                cells.append("" if value is None else _cell(value))
        while cells and cells[-1] == "":
            cells.pop()
        lines.append(f" {CELL_SEPARATOR} ".join(cells))
    return "\n".join(lines)


def _flag(text: str) -> bool:
    return text.strip().lower() in _YES


def _value(text: str) -> bool | str:
    lowered = text.strip().lower()
    if lowered in _YES:
        return True
    if lowered in _NO:
        return False
    return text.strip()


def decode_rows(spec: FieldSpec, text: str) -> list[dict[str, Any]]:
    items = []
    for line in (text or "").splitlines():
        if not line.strip():
            continue
        cells = [c.strip() for c in line.split(CELL_SEPARATOR)]
        item: dict[str, Any] = {}
        position = 0
        for column in spec.columns:
            if column.kind == "rest":
                item[column.name] = [_value(c) for c in cells[position:]]
                position = len(cells)
                continue
            cell = cells[position] if position < len(cells) else ""
            position += 1
            if column.kind == "link_label":
                if cell:
                    item.setdefault(column.name, {})["label"] = cell
            elif column.kind == "link_href":
                if cell:
                    item.setdefault(column.name, {})["href"] = cell
            elif column.kind == "bool":
                if cell:
                    item[column.name] = _flag(cell)
            elif cell:
                item[column.name] = cell
        items.append(item)
    return items


# ---- the form of one block -------------------------------------------------------------------


def _media_choices() -> list[tuple[str, str]]:
    from .models import MediaAsset

    assets = MediaAsset.objects.filter(archived_at__isnull=True).order_by("filename")
    return [("", "—")] + [
        (str(a.public_id), f"{a.filename} — {a.alt_text_en}"[:120]) for a in assets
    ]


def build_form_class(block_type: str) -> type[forms.Form]:
    attrs: dict[str, Any] = {
        "type": forms.CharField(widget=forms.HiddenInput),
        "id": forms.CharField(widget=forms.HiddenInput),
        "delete": forms.BooleanField(required=False, label=_("Remove this block")),
    }
    for spec in field_specs(block_type):
        label = spec.label + ("" if spec.required else f" ({_('optional')})")
        if spec.kind == "link":
            attrs[f"{spec.name}__label"] = forms.CharField(
                required=False, label=f"{label} — {_('label')}"
            )
            attrs[f"{spec.name}__href"] = forms.CharField(
                required=False, label=f"{label} — {_('address')}"
            )
        elif spec.kind == "media":
            attrs[spec.name] = forms.ChoiceField(required=False, label=label, choices=())
        elif spec.kind in ("choice", "int_choice"):
            choices = [("", "—")] + [(str(c), str(c)) for c in spec.choices]
            attrs[spec.name] = forms.ChoiceField(required=False, label=label, choices=choices)
        elif spec.kind == "bool":
            attrs[spec.name] = forms.BooleanField(required=False, label=label)
        elif spec.kind == "rows":
            help_text = " | ".join(c.label for c in spec.columns)
            attrs[spec.name] = forms.CharField(
                required=False,
                label=label,
                widget=forms.Textarea(attrs={"rows": 6, "class": "vLargeTextField"}),
                help_text=_("One item per line: %(columns)s") % {"columns": help_text},
            )
        elif spec.kind == "lines":
            attrs[spec.name] = forms.CharField(
                required=False,
                label=label,
                widget=forms.Textarea(attrs={"rows": 4}),
                help_text=_("One per line."),
            )
        elif spec.kind in ("textarea", "richtext"):
            rows = 10 if spec.kind == "richtext" else 3
            attrs[spec.name] = forms.CharField(
                required=False,
                label=label,
                widget=forms.Textarea(attrs={"rows": rows, "class": "vLargeTextField"}),
                help_text=_("HTML: headings, paragraphs, lists, links. Sanitised on save.")
                if spec.kind == "richtext"
                else "",
            )
        else:
            attrs[spec.name] = forms.CharField(
                required=False,
                label=label,
                widget=forms.TextInput(attrs={"class": "vTextField"}),
            )
    return type(f"{block_type.title().replace('_', '')}BlockForm", (forms.Form,), attrs)


@cache
def form_class(block_type: str) -> type[forms.Form]:
    return build_form_class(block_type)


def initial(block: dict[str, Any]) -> dict[str, Any]:
    """Form values of a stored block."""
    values: dict[str, Any] = {"type": block["type"], "id": block["id"]}
    data = block.get("data", {})
    for spec in field_specs(block["type"]):
        value = data.get(spec.name)
        if spec.kind == "link":
            values[f"{spec.name}__label"] = (value or {}).get("label", "")
            values[f"{spec.name}__href"] = (value or {}).get("href", "")
        elif spec.kind == "rows":
            values[spec.name] = encode_rows(spec, value or [])
        elif spec.kind == "lines":
            values[spec.name] = "\n".join(value or [])
        elif spec.kind == "bool":
            values[spec.name] = bool(value)
        elif value is not None:
            values[spec.name] = str(value)
    return values


def to_block(block_type: str, values: dict[str, Any]) -> dict[str, Any]:
    """The block a submitted form describes (empty optional values left out)."""
    data: dict[str, Any] = {}
    for spec in field_specs(block_type):
        if spec.kind == "link":
            label = str(values.get(f"{spec.name}__label") or "").strip()
            href = str(values.get(f"{spec.name}__href") or "").strip()
            if label or href:
                data[spec.name] = {"label": label, "href": href}
            continue
        raw = values.get(spec.name)
        if spec.kind == "bool":
            data[spec.name] = bool(raw)
        elif spec.kind == "rows":
            items = decode_rows(spec, str(raw or ""))
            if items:
                data[spec.name] = items
        elif spec.kind == "lines":
            lines = [line.strip() for line in str(raw or "").splitlines() if line.strip()]
            if lines:
                data[spec.name] = lines
        elif spec.kind == "int_choice":
            text = str(raw or "").strip()
            if text:
                data[spec.name] = int(text) if re.fullmatch(r"-?\d+", text) else text
        else:
            text = str(raw or "")
            if text.strip():
                data[spec.name] = text.strip() if spec.kind != "richtext" else text
    return {"id": str(values.get("id") or ""), "type": block_type, "data": data}


@dataclass
class BlockRow:
    """One block on the editor screen: its form and the problems found in it."""

    position: int
    block_type: str
    title: str
    form: forms.Form
    problems: list[dict[str, Any]] = field(default_factory=list)


def bound_form(block_type: str, prefix: str, data: Any = None, initial_values: Any = None) -> Any:
    form = form_class(block_type)(data=data, prefix=prefix, initial=initial_values)
    for spec in field_specs(block_type):
        if spec.kind == "media":
            media_field = form.fields[spec.name]
            if isinstance(media_field, forms.ChoiceField):
                media_field.choices = _media_choices()
    return form


def blocks_json(value: list[dict[str, Any]]) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False)
