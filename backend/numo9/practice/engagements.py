"""Engagements (O-02): creation with price snapshots, numbering and who may work on what.

- ``served_organisations(practice, user)`` — the organisations the practice actively serves that
  the user may access (A-01 resolver: practice admins all of them, staff those they are assigned
  to directly or through a group). Engagements of other organisations don't exist for the user.
- ``create_engagement(practice, organisation, lines=…, user=…)`` — only for a served organisation
  the user may access (``practice.engagement.not_served``); each line takes a live, purchasable
  service of the practice (``practice.service.archived`` / ``no_price`` otherwise) and snapshots
  its name, billing type, unit, tax code and the price **on the engagement date**; a different
  unit price needs a reason (``practice.engagement.override_reason``). Numbers are ``ENG-0001``…
  per practice, taken under a row lock of the practice's settings.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.utils.translation import gettext as _

from numo9.tenancy.access import accessible_organisations
from numo9.tenancy.models import Organisation, Practice, PracticeMember

from . import catalogue
from .models import Engagement, EngagementLine, PracticeSettings, Service
from .settings import settings_for


def _refuse(field: str, message: str, code: str) -> ValidationError:
    return ValidationError({field: [ValidationError(message, code=code)]})


def served_organisations(practice: Practice, user: Any) -> QuerySet[Organisation]:
    return (
        accessible_organisations(user)
        .filter(practice_assignments__practice=practice, practice_assignments__active=True)
        .distinct()
    )


def may_work_on(practice: Practice, user: Any, organisation: Organisation) -> bool:
    return served_organisations(practice, user).filter(pk=organisation.pk).exists()


def visible_engagements(practice: Practice, user: Any) -> QuerySet[Engagement]:
    """The practice's live engagements of organisations the user may access."""
    return Engagement.objects.for_practice(practice).filter(
        deleted_at__isnull=True,
        organisation__in=served_organisations(practice, user).values("pk"),
    )


def next_number(practice: Practice) -> str:
    """``ENG-0001``… — the next number of the practice (call inside a transaction)."""
    settings_for(practice)
    PracticeSettings.objects.for_practice(practice).select_for_update().get()
    numbers = Engagement._base_manager.filter(practice=practice).values_list("number", flat=True)
    highest = max(
        (int(n[4:]) for n in numbers if n.startswith("ENG-") and n[4:].isdigit()), default=0
    )
    return f"ENG-{highest + 1:04d}"


@dataclass(frozen=True)
class LineInput:
    service: Service
    quantity: Any = 1
    unit_price: Any = None  # None = the catalogue price on the engagement date
    override_reason: str = ""


def _decimal(value: Any, field: str) -> Decimal:
    try:
        return Decimal(str(value).replace(",", "")).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        raise _refuse(
            field, _("Enter an amount, e.g. 350.00."), "practice.engagement.amount"
        ) from None


def snapshot_line(
    engagement: Engagement, item: LineInput, position: int, *, user: Any = None
) -> EngagementLine:
    service = item.service
    if service.practice_id != engagement.practice_id:
        raise _refuse("lines", _("Choose one of the practice's services."), "practice.service")
    price = catalogue.ensure_purchasable(service, engagement.engagement_date)
    quantity = _decimal(item.quantity, "quantity")
    if quantity <= 0:
        raise _refuse(
            "quantity", _("The quantity must be more than 0."), "practice.engagement.quantity"
        )
    unit = (
        price.amount if item.unit_price in (None, "") else _decimal(item.unit_price, "unit_price")
    )
    reason = " ".join((item.override_reason or "").split())
    if unit < 0:
        raise _refuse("unit_price", _("A price is 0.00 or more."), "practice.engagement.amount")
    if unit != price.amount and not reason:
        raise _refuse(
            "override_reason",
            _("Say why %(service)s is billed at another price than the catalogue's %(price)s.")
            % {"service": service.name, "price": f"{price.amount:.2f}"},
            "practice.engagement.override_reason",
        )
    line = EngagementLine(
        practice_id=engagement.practice_id,
        engagement=engagement,
        position=position,
        service=service,
        description=service.name,
        billing_type=service.billing_type,
        unit_label=service.unit_label,
        tax_code=service.default_tax_code,
        quantity=quantity,
        unit_price=unit,
        catalogue_price=price.amount,
        override_reason=reason if unit != price.amount else "",
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    line.save()
    return line


@transaction.atomic
def create_engagement(
    practice: Practice,
    organisation: Organisation,
    *,
    lines: list[LineInput],
    user: Any = None,
    title: str = "",
    engagement_date: dt.date | None = None,
    period_start: dt.date | None = None,
    period_end: dt.date | None = None,
    due_date: dt.date | None = None,
    owner_staff: PracticeMember | None = None,
    notes: str = "",
    recurs: bool = False,
    recurring_parent: Engagement | None = None,
    recurrence_key: str = "",
    check_access: bool = True,
) -> Engagement:
    if check_access and not may_work_on(practice, user, organisation):
        raise _refuse(
            "organisation",
            _("Choose an organisation this practice serves and you're assigned to."),
            "practice.engagement.not_served",
        )
    if not lines:
        raise _refuse("lines", _("Add at least one service."), "practice.engagement.no_lines")
    if owner_staff is not None and owner_staff.practice_id != practice.pk:
        raise _refuse(
            "owner_staff", _("Choose a member of the practice."), "practice.engagement.owner"
        )
    if period_start and period_end and period_end < period_start:
        raise _refuse(
            "period_end", _("The period can't end before it starts."), "practice.engagement.period"
        )
    day = engagement_date or catalogue.today()
    engagement = Engagement(
        practice=practice,
        organisation=organisation,
        number=next_number(practice),
        title=(" ".join(title.split()) or lines[0].service.name)[:200],
        engagement_date=day,
        period_start=period_start,
        period_end=period_end,
        due_date=due_date,
        owner_staff=owner_staff,
        notes=notes,
        recurs=recurs,
        recurring_parent=recurring_parent,
        recurrence_key=recurrence_key,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    engagement.save()
    for position, item in enumerate(lines):
        snapshot_line(engagement, item, position, user=user)
    from .states import record

    record(engagement, "", engagement.status, user=user, via="created")  # the activity's start
    return engagement


def total(engagement: Engagement) -> Decimal:
    return sum(
        (
            line.amount
            for line in EngagementLine.objects.for_practice(engagement.practice_id).filter(
                engagement=engagement
            )
        ),
        Decimal("0.00"),
    )


def usage_count(service: Service) -> int:
    """Engagements using the service (O-01-T13: a used service can't be deleted)."""
    return (
        Engagement.objects.for_practice(service.practice_id)
        .filter(deleted_at__isnull=True, lines__service=service)
        .distinct()
        .count()
    )
