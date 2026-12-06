"""The deliverables checklist of a service (O-01-T03): a JSON list validated against one schema.

Each item is ``{"key", "label", "kind", "due_offset_days"}``:

- ``key`` — stable slug (``[a-z0-9_]{1,40}``), unique in the list; engagements (O-02), tasks
  (O-06) and document requests (O-03) generated from the item keep it as their source key;
- ``label`` — 1–120 characters, what the staff member or client reads;
- ``kind`` — ``task`` (work for staff), ``document`` (something the client provides, O-03) or
  ``review`` (a reviewer's sign-off);
- ``due_offset_days`` — optional, 0–365: due this many days after the engagement starts.

At most 50 items. ``validate_deliverables(value)`` returns the normalised list or raises
``ValidationError`` with code ``practice.service.deliverables`` naming the item.
"""

from __future__ import annotations

import re
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

KINDS = ("task", "document", "review")
MAX_ITEMS = 50
LABEL_MAX = 120
KEY = re.compile(r"^[a-z0-9_]{1,40}$")
FIELDS = frozenset({"key", "label", "kind", "due_offset_days"})

#: JSON schema of the list (documentation and the OpenAPI description; validation is below).
SCHEMA: dict[str, Any] = {
    "type": "array",
    "maxItems": MAX_ITEMS,
    "items": {
        "type": "object",
        "additionalProperties": False,
        "required": ["key", "label", "kind"],
        "properties": {
            "key": {"type": "string", "pattern": KEY.pattern},
            "label": {"type": "string", "minLength": 1, "maxLength": LABEL_MAX},
            "kind": {"enum": list(KINDS)},
            "due_offset_days": {"type": ["integer", "null"], "minimum": 0, "maximum": 365},
        },
    },
}


def _refuse(message: str, **params: Any) -> ValidationError:
    return ValidationError(
        message % params if params else message, code="practice.service.deliverables"
    )


def validate_deliverables(value: Any) -> list[dict[str, Any]]:
    if value in (None, ""):
        return []
    if not isinstance(value, list):
        raise _refuse(_("The deliverables checklist must be a list of items."))
    if len(value) > MAX_ITEMS:
        raise _refuse(_("A checklist has at most %(max)d items."), max=MAX_ITEMS)
    cleaned: list[dict[str, Any]] = []
    seen: set[str] = set()
    for position, item in enumerate(value, start=1):
        if not isinstance(item, dict) or set(item) - FIELDS:
            raise _refuse(_("Checklist item %(n)d isn't a valid item."), n=position)
        key = item.get("key")
        label = " ".join(str(item.get("label") or "").split())
        kind = item.get("kind")
        offset = item.get("due_offset_days")
        if not isinstance(key, str) or not KEY.match(key):
            raise _refuse(
                _("Checklist item %(n)d needs a key of lower-case letters, digits and _."),
                n=position,
            )
        if key in seen:
            raise _refuse(_("Two checklist items use the key %(key)s."), key=key)
        if not label or len(label) > LABEL_MAX:
            raise _refuse(
                _("Checklist item %(n)d needs a label of 1 to %(max)d characters."),
                n=position,
                max=LABEL_MAX,
            )
        if kind not in KINDS:
            raise _refuse(
                _("Checklist item %(n)d must be a task, a document or a review."), n=position
            )
        if offset is not None and (
            isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset <= 365
        ):
            raise _refuse(
                _("Checklist item %(n)d: the due date is 0 to 365 days after the start."),
                n=position,
            )
        seen.add(key)
        cleaned.append({"key": key, "label": label, "kind": kind, "due_offset_days": offset})
    return cleaned
