"""Custom deadline entries (O-04-T07): the only deadlines people write.

``add_custom(organisation, title=…, due_date=…, note=…, user=…)`` — a ``custom`` deadline (not
derived) on the given date (custom dates don't roll, ``DeadlineRule``), due 23:59:59 in the
organisation's time zone; ``update_custom(deadline, …)`` changes title, date or note;
``delete_custom(deadline)`` soft-deletes it. Derived deadlines are refused
(``deadlines.derived_read_only``): they change at their source. Every change is audited
(``deadlines.custom.created`` / ``updated`` / ``deleted``).
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .generators import Context
from .keys import natural_key
from .models import Deadline, DeadlineType

TITLE_MAX = 200


def _refuse(field: str, message: str, code: str) -> ValidationError:
    return ValidationError({field: [ValidationError(message, code=code)]})


def _title(value: Any) -> str:
    title = " ".join(str(value or "").split())
    if not title:
        raise _refuse("title", _("Give the deadline a title."), "deadlines.title")
    if len(title) > TITLE_MAX:
        raise _refuse(
            "title",
            _("Keep the title to %(max)s characters.") % {"max": TITLE_MAX},
            "deadlines.title",
        )
    return title


def _date(value: Any) -> dt.date:
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise _refuse("due_date", _("Use a date like 2027-03-31."), "deadlines.due_date") from None


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _dated(deadline: Deadline, ctx: Context, due: dt.date) -> None:
    rolled = ctx.roller.roll(DeadlineType.CUSTOM, due)
    deadline.nominal_due_date = due
    deadline.due_date = rolled.date
    deadline.due_at = ctx.due_at(rolled.date)


def add_custom(
    organisation: Any, *, title: Any, due_date: Any, note: str = "", user: Any = None
) -> Deadline:
    from numo9.audit.service import record

    from .status import resolve

    with org_context(organisation), transaction.atomic():
        ctx = Context.of(organisation)
        ident = uuid.uuid4()
        deadline = Deadline(
            organisation=organisation,
            public_id=ident,
            type=DeadlineType.CUSTOM,
            derived=False,
            label=_title(title),
            note=str(note or "")[:2000],
            natural_key=natural_key(organisation, DeadlineType.CUSTOM, None, str(ident)),
            created_by=_person(user),
            generated_at=timezone.now(),
        )
        _dated(deadline, ctx, _date(due_date))
        deadline.status = resolve(deadline, timezone.now())
        deadline.save()
        record(
            "deadlines.custom.created",
            obj=deadline,
            actor=user,
            meta={"title": deadline.label, "due_date": deadline.due_date.isoformat()},
        )
        return deadline


def _editable(deadline: Deadline) -> None:
    if deadline.derived:
        raise _refuse(
            "non_field_errors",
            _("This deadline comes from its source: change it there."),
            "deadlines.derived_read_only",
        )


def update_custom(deadline: Deadline, *, user: Any = None, **changes: Any) -> Deadline:
    from numo9.audit.service import record

    from .status import resolve

    _editable(deadline)
    with org_context(deadline.organisation), transaction.atomic():
        before = {
            "title": deadline.label,
            "due_date": deadline.due_date.isoformat(),
            "note": deadline.note,
        }
        if "title" in changes:
            deadline.label = _title(changes["title"])
        if "note" in changes:
            deadline.note = str(changes["note"] or "")[:2000]
        if "due_date" in changes:
            _dated(deadline, Context.of(deadline.organisation), _date(changes["due_date"]))
        deadline.status = resolve(deadline, timezone.now())
        deadline.save()
        after = {
            "title": deadline.label,
            "due_date": deadline.due_date.isoformat(),
            "note": deadline.note,
        }
        record(
            "deadlines.custom.updated",
            obj=deadline,
            actor=user,
            changes={k: [before[k], after[k]] for k in before if before[k] != after[k]},
        )
        return deadline


def delete_custom(deadline: Deadline, *, user: Any = None) -> None:
    from numo9.audit.service import record

    _editable(deadline)
    with org_context(deadline.organisation), transaction.atomic():
        deadline.deleted_at = timezone.now()
        deadline.save(update_fields=["deleted_at", "updated_at"])
        record("deadlines.custom.deleted", obj=deadline, actor=user)
