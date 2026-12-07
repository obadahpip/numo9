"""``manage.py datadict_docs`` — generate the data dictionary pages of the docs (T-04-T06).

    python manage.py datadict_docs           # (re)write docs/reference/schema/*.md
    python manage.py datadict_docs --check   # CI: fail when a page is out of date, a model has no
                                             # description, or a page is missing from the nav

One page per Django app of Numo9 (``docs/reference/schema/<app>.md``) with a Mermaid ER diagram
of the app's tables and, per table, its description and every column (type, null, description,
reference). Descriptions come from the code: the model's docstring (first paragraph) and each
field's ``help_text`` (else its verbose name); choices are listed. Models that predate the rule
have their description in ``numo9.platform.datadict_descriptions``. Tables with hand-written notes
in ``docs/reference/data-dictionary.md`` (ledger, revisions, conversion…) link to them.

CI fails when a model has neither a docstring nor a description entry — every business model is
described — and when the committed pages differ from the code (the backend job runs ``--check``,
the docs job builds the pages with ``mkdocs build --strict``).
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from django.apps import AppConfig, apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import models
from django.utils import translation

from numo9.platform.datadict_descriptions import DESCRIPTIONS

DOCS_DIR = Path(settings.BASE_DIR).parent / "docs"
DEFAULT_OUTPUT = DOCS_DIR / "reference" / "schema"
MANUAL = DOCS_DIR / "reference" / "data-dictionary.md"
MKDOCS = Path(settings.BASE_DIR).parent / "mkdocs.yml"

#: References every organisation-/practice-owned table has: listed in the column table, left out
#: of the diagrams so the diagrams show the business relations.
UBIQUITOUS = {"tenancy_organisation", "tenancy_practice", "accounts_user"}
MAX_CHOICES = 12


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def numo9_models() -> list[type[models.Model]]:
    found = [
        m
        for m in apps.get_models()
        if m.__module__.startswith("numo9.") and not m._meta.proxy and m._meta.managed
    ]
    return sorted(found, key=lambda m: (m._meta.app_label, m._meta.db_table))


def _own_docstring(model: type[models.Model]) -> str:
    """The class's own docstring (Django writes ``Name(field, …)`` when there is none)."""
    doc = model.__dict__.get("__doc__") or ""
    if not doc or doc.startswith(f"{model.__name__}("):
        return ""
    return doc


def description(model: type[models.Model]) -> str:
    """First paragraph of the docstring, else the descriptions file; '' when neither."""
    doc = _own_docstring(model)
    if doc:
        first = re.split(r"\n\s*\n", doc.strip(), maxsplit=1)[0]
        return " ".join(first.split())
    return DESCRIPTIONS.get(model._meta.label, "")


def _type(field: models.Field[Any, Any]) -> str:
    kind = field.get_internal_type().removesuffix("Field") or field.get_internal_type()
    max_length = getattr(field, "max_length", None)
    if isinstance(field, models.DecimalField):
        return f"Decimal({field.max_digits},{field.decimal_places})"
    if max_length and not field.is_relation and not isinstance(field, models.UUIDField):
        return f"{kind}({max_length})"
    return kind


def _choices(field: models.Field[Any, Any]) -> str:
    choices = list(field.flatchoices) if field.choices else []
    if not choices:
        return ""
    values = [f"`{value}`" for value, _label in choices if value not in ("", None)]
    if len(values) > MAX_CHOICES:
        return f" Choices: {', '.join(values[:MAX_CHOICES])}, … ({len(values)} in all)."
    return f" Choices: {', '.join(values)}." if values else ""


def field_row(field: models.Field[Any, Any]) -> str:
    help_text = str(field.help_text or "")
    text = help_text or str(field.verbose_name or field.name)
    text = text[:1].upper() + text[1:]
    if text and text[-1] not in ".!?)":
        text += "."
    if field.primary_key:
        text = text[:-1] + " (primary key)."
    if field.unique and not field.primary_key:
        text = text[:-1] + " (unique)." if text.endswith(".") else text + " (unique)"
    text += _choices(field)
    reference = ""
    if field.is_relation and field.related_model is not None:
        related = field.related_model
        target = related._meta.db_table if isinstance(related, type) else str(related)
        on_delete = ""
        remote = getattr(field, "remote_field", None)
        if remote is not None and getattr(remote, "on_delete", None) is not None:
            on_delete = f" ({remote.on_delete.__name__})"
        reference = f"`{target}`{on_delete}"
    null = "yes" if field.null else "no"
    return f"| `{field.column}` | {_type(field)} | {null} | {_cell(text)} | {reference} |"


def _ownership(model: type[models.Model]) -> str:
    names = {f.name for f in model._meta.concrete_fields}
    if "organisation" in names:
        return "organisation-owned (row-level security by organisation)"
    if "practice" in names:
        return "practice-owned"
    return "platform-wide"


def manual_anchors() -> set[str]:
    if not MANUAL.exists():
        return set()
    return set(re.findall(r"\{\s*#([a-z0-9-]+)\s*\}", MANUAL.read_text(encoding="utf-8")))


def _manual_anchor(table: str, anchors: set[str]) -> str | None:
    candidate = table.replace("_", "-", 1)
    return candidate if candidate in anchors else None


def er_diagram(app_models: list[type[models.Model]]) -> list[str]:
    lines = ["```mermaid", "erDiagram"]
    relations: list[str] = []
    entities: list[str] = []
    for model in app_models:
        table = model._meta.db_table
        entities.append(f"    {table}")
        for field in model._meta.get_fields():
            if not getattr(field, "concrete", False) and not field.many_to_many:
                continue
            if not field.is_relation or field.related_model is None:
                continue
            if field.auto_created and not field.concrete:
                continue
            related = field.related_model
            if not isinstance(related, type):
                continue
            target = related._meta.db_table
            if target in UBIQUITOUS:
                continue
            if field.many_to_many:
                shape = "}o--o{"
            elif field.one_to_one:
                shape = "|o--||" if field.null else "||--||"
            else:
                shape = "}o--o|" if field.null else "}o--||"
            relations.append(f'    {table} {shape} {target} : "{field.name}"')
    if not relations:
        lines += entities
    lines += relations
    lines.append("```")
    return lines


def _app_title(config: AppConfig) -> str:
    name = str(config.verbose_name)
    return name if name.lower() != config.label else config.label.replace("_", " ").title()


def render_app(config: AppConfig, app_models: list[type[models.Model]], anchors: set[str]) -> str:
    plural = "s" if len(app_models) != 1 else ""
    lines = [
        f"# {_app_title(config)} (`{config.label}`)",
        "",
        "<!-- Generated by `python manage.py datadict_docs` from the models (T-04-T06). "
        "Do not edit: change the model's docstring or help_text and run the command. -->",
        "",
        f"{len(app_models)} table{plural} in `{config.name}`. "
        "Relations to the organisation, practice and user tables are left out of the diagram; "
        "they are in each column table. Back to the [data dictionary index](index.md).",
        "",
        *er_diagram(app_models),
    ]
    for model in app_models:
        meta = model._meta
        table = meta.db_table
        title = str(meta.verbose_name)
        title = title[:1].upper() + title[1:]
        lines += [
            "",
            f"## `{table}` — {_cell(title)} {{ #{table.replace('_', '-')} }}",
            "",
            _cell(description(model)) or "_No description._",
            "",
            f"Model `{meta.label}` · {_ownership(model)}.",
        ]
        anchor = _manual_anchor(table, anchors)
        if anchor:
            lines.append(f"Hand-written notes: [data dictionary](../data-dictionary.md#{anchor}).")
        lines += [
            "",
            "| Column | Type | Null | Description | References |",
            "|---|---|---|---|---|",
            *(field_row(f) for f in meta.concrete_fields),
        ]
        many = list(meta.local_many_to_many)
        if many:
            lines.append("")
            for field in many:
                through = field.remote_field.through._meta.db_table  # type: ignore[union-attr]
                target = field.related_model._meta.db_table
                lines.append(f"- `{field.name}`: many-to-many with `{target}` through `{through}`.")
    return "\n".join(lines) + "\n"


def render_index(
    grouped: dict[str, list[type[models.Model]]], configs: dict[str, AppConfig]
) -> str:
    total = sum(len(v) for v in grouped.values())
    fields = [f for ms in grouped.values() for m in ms for f in m._meta.concrete_fields]
    with_help = sum(1 for f in fields if f.help_text)
    lines = [
        "# Data dictionary — tables by module",
        "",
        "<!-- Generated by `python manage.py datadict_docs` (T-04-T06). Do not edit. -->",
        "",
        f"Every table of Numo9 — **{total}** tables in **{len(grouped)}** modules, "
        f"**{len(fields)}** columns — generated from the models: descriptions from model "
        "docstrings and field `help_text`, ER diagrams from the foreign keys. CI fails when a "
        "model has no description or when these pages are out of date. Hand-written notes on the "
        "ledger, invoice revisions, conversion and other design-heavy tables are in the "
        "[data dictionary notes](../data-dictionary.md); external references used by the "
        "importer are explained in "
        "[External references](../data-dictionary.md#external-references).",
        "",
        f"Columns with a written `help_text`: {with_help} of {len(fields)}; the others show the "
        "field's verbose name.",
        "",
        "| Module | Tables |",
        "|---|---|",
    ]
    for label, app_models in grouped.items():
        lines.append(f"| [{_cell(_app_title(configs[label]))}]({label}.md) | {len(app_models)} |")
    return "\n".join(lines) + "\n"


def render_all() -> dict[str, str]:
    """File name → content of every generated page."""
    grouped: dict[str, list[type[models.Model]]] = defaultdict(list)
    for model in numo9_models():
        grouped[model._meta.app_label].append(model)
    grouped = dict(sorted(grouped.items()))
    configs = {label: apps.get_app_config(label) for label in grouped}
    anchors = manual_anchors()
    with translation.override("en-ca"):
        pages = {
            f"{label}.md": render_app(configs[label], ms, anchors) for label, ms in grouped.items()
        }
        pages["index.md"] = render_index(grouped, configs)
    return pages


def problems(pages: dict[str, str], nav_text: str) -> list[str]:
    found: list[str] = []
    for model in numo9_models():
        if not description(model):
            found.append(
                f"{model._meta.label} has no description: add a class docstring "
                "(first paragraph = what one row is)."
            )
        elif _own_docstring(model) and model._meta.label in DESCRIPTIONS:
            found.append(
                f"{model._meta.label} has a docstring now: remove its entry from "
                "numo9/platform/datadict_descriptions.py."
            )
    labels = {m._meta.label for m in numo9_models()}
    found += [
        f"datadict_descriptions has an entry for {label}, which is not a model."
        for label in sorted(set(DESCRIPTIONS) - labels)
    ]
    found += [
        f"reference/schema/{name} is not in the mkdocs.yml nav."
        for name in sorted(pages)
        if f"reference/schema/{name}" not in nav_text
    ]
    return found


class Command(BaseCommand):
    help = "Generate the data dictionary pages (or --check that they are complete and current)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
        parser.add_argument("--check", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        output: Path = options["output"]
        pages = render_all()
        nav_text = MKDOCS.read_text(encoding="utf-8") if MKDOCS.exists() else ""
        if options["check"]:
            issues = problems(pages, nav_text)
            existing = {p.name for p in output.glob("*.md")} if output.exists() else set()
            for name, text in pages.items():
                path = output / name
                current = path.read_text(encoding="utf-8") if path.exists() else ""
                if current.replace("\r\n", "\n") != text:
                    issues.append(f"{path} is out of date: run `python manage.py datadict_docs`.")
            issues += [
                f"{output / name} belongs to no app any more: delete it."
                for name in sorted(existing - set(pages))
            ]
            if issues:
                raise CommandError("\n".join(issues))
            self.stdout.write(f"Data dictionary is up to date ({len(pages) - 1} modules).")
            return
        output.mkdir(parents=True, exist_ok=True)
        for name, text in pages.items():
            (output / name).write_text(text, encoding="utf-8")
        for stale in output.glob("*.md"):
            if stale.name not in pages:
                stale.unlink()
        self.stdout.write(f"{len(pages) - 1} module pages written to {output}")
        for issue in problems(pages, nav_text):
            self.stderr.write(issue)
