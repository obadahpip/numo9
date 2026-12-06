"""T4 / T4A / RL-1 boxes and other-information codes (N-03-T03): the reference table behind the
box / code picker and the item-type validation.

``seed_box_codes()`` loads ``data/slip_box_codes.json`` (86 rows: 22 T4 boxes, 28 T4
other-information codes, 13 T4A boxes, 23 RL-1 boxes — titles and descriptions in English and
French, the box that already includes each amount). It is idempotent: missing rows are added,
changed text is updated, rows no longer in the file are deactivated (kept for history). The data
migration ``payroll 0010`` runs it, and so does ``post_migrate`` (a test flush wipes platform
rows). Numo9 reference data, to be confirmed by the client's accountant (N-03 risks).

``search(query, slip=None, language="en")`` — the picker: the code itself (``40``, ``16a``) or
words of the title / description in either language, codes first, then title matches.
``find(slip, code)`` — one active row or None. ``reporting_of(type)`` — where a pay item type's
amounts land on the slips (N-03-T10; the slips of N-08 read it).
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

SEED_FILE = Path(__file__).parent / "data" / "slip_box_codes.json"


@cache
def load_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return data


def seed_box_codes(model: Any = None) -> int:
    """Create or refresh the reference rows; returns how many were added."""
    if model is None:
        from .models import T4BoxCode

        model = T4BoxCode
    rows = load_seed()["rows"]
    keep: set[tuple[str, str]] = set()
    added = 0
    for sort, row in enumerate(rows):
        keep.add((row["slip"], row["code"]))
        values = {
            "kind": row["kind"],
            "title": row["title"],
            "title_fr": row["title_fr"],
            "description": row["description"],
            "description_fr": row["description_fr"],
            "included_in": row["included_in"],
            "sort": sort,
            "active": True,
        }
        _obj, created = model.objects.update_or_create(
            slip=row["slip"], code=row["code"], defaults=values
        )
        added += int(created)
    for obj in model.objects.filter(active=True):
        if (obj.slip, obj.code) not in keep:
            obj.active = False
            obj.save(update_fields=["active"])
    return added


def _normal(text: str) -> str:
    return " ".join(text.lower().split())


def search(query: str = "", slip: str | None = None, language: str = "en") -> list[Any]:
    """Active rows matching ``query`` (module docstring), in picker order."""
    from django.db.models import Q

    from .models import T4BoxCode

    rows = T4BoxCode.objects.filter(active=True)
    if slip:
        rows = rows.filter(slip=slip)
    text = _normal(query or "")
    if not text:
        return list(rows)
    words = text.split()
    matches = rows
    for word in words:
        matches = matches.filter(
            Q(code__iexact=word)
            | Q(title__icontains=word)
            | Q(title_fr__icontains=word)
            | Q(description__icontains=word)
            | Q(description_fr__icontains=word)
        )
    exact = [r for r in matches if r.code.lower() == text]
    by_code = [r for r in matches if r.code.lower().startswith(text) and r not in exact]
    rest = [r for r in matches if r not in exact and r not in by_code]
    prefix = list(rows.filter(code__istartswith=text).exclude(pk__in=[r.pk for r in matches]))
    titled = [r for r in rest if text in _normal(r.title_in(language))]
    others = [r for r in rest if r not in titled]
    return exact + by_code + prefix + titled + others


def find(slip: str, code: str) -> Any:
    from .models import T4BoxCode

    return T4BoxCode.objects.filter(
        slip=slip, code__iexact=(code or "").strip(), active=True
    ).first()


def reporting_of(item_type: Any) -> list[tuple[str, str]]:
    """Where a type's amounts land: ``[(slip, box or code)]`` — its T4 box and code (with the box
    the code is included in), T4A box, RL-1 box (with its including box). Empty when not
    reported. Order: T4 boxes, T4 codes, T4A, RL-1."""
    found: list[tuple[str, str]] = []

    def add(slip: str, code: str) -> None:
        if code and (slip, code) not in found:
            found.append((slip, code))

    t4_code = find("T4", item_type.t4_code) if item_type.t4_code else None
    add("T4", item_type.t4_box)
    if t4_code is not None:
        add("T4", t4_code.included_in)
    add("T4", item_type.t4_code)
    add("T4A", item_type.t4a_box)
    rl1 = find("RL1", item_type.rl1_box) if item_type.rl1_box else None
    if rl1 is not None:
        add("RL1", rl1.included_in)
    add("RL1", item_type.rl1_box)
    return found
