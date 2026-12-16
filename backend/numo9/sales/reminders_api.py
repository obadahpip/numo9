"""Invoice reminders API (D-07-T09), under ``/api/v1/o/<org>/``. Feature keys
``accounting.invoice_reminders.read`` / ``.write``; permissions ``sales.invoices.view`` to see
schedules, previews and the log, ``sales.invoices.send`` to change a schedule (it emails
customers), ``sales.invoices.write`` to pause an invoice's reminders or flag a dispute.

- ``GET reminders/schedules`` — the schedules (the default one is seeded the first time: −7, 0,
  +7, +14, +30 — **off**, so nothing reaches customers until someone turns reminders on), with
  their steps and the templates and channels a step can use;
  ``POST reminders/schedules`` — a new schedule ``{name, is_active, is_default, window_start,
  window_end, business_days_only, daily_cap_per_contact, steps}``;
- ``GET`` / ``PATCH`` / ``DELETE reminders/schedules/<id>`` — one schedule; ``PATCH`` with
  ``steps`` replaces the steps: ``[{id?, offset_days, template, channel, min_amount, escalation,
  is_active}]``. A step is matched by its day and channel first (so moving −7 away and back
  keeps its log: never a second reminder for the same step), then by ``id``; steps left out are
  removed (soft-deleted, the log keeps them). Two steps can't share a day and a channel;
  ``DELETE`` removes a schedule that isn't the default;
- ``GET reminders/preview`` ``?template=&offset_days=&invoice=&language=`` — the reminder
  rendered (subject, text, HTML) with a real invoice: the one given, else the most recently due
  open invoice; sample figures when there is none;
- ``GET reminders/log`` ``?invoice=&customer=&status=&page=`` — what the reminder run did, newest
  first, 50 a page;
- ``GET invoices/<id>/reminders`` — one invoice: whether its reminders are paused, the dispute,
  the customer's opt-out and credit hold, its eligibility now, its log and the schedule's steps
  with their days (``sent`` / ``skipped`` / … from the log, ``due`` or ``upcoming``);
- ``POST invoices/<id>/reminders/pause`` ``{paused}`` — pause or resume (``reminders``);
- ``POST invoices/<id>/dispute`` ``{disputed, reason}`` — flag or resolve a dispute
  (``disputes``, D-07-T07);
- ``POST invoices/<id>/reminders/send`` ``{language?, dry_run?}`` — a reminder sent by hand now
  (Y-02-T21, ``reminder_runs.send_manual_reminder``): the template of the invoice's day, by email,
  logged without a step. ``dry_run`` answers the preview only ``{eligible, reason, template,
  offset_days, language, to, subject, text, html, amount_due, number}`` (200); a send answers
  ``{"log": row, "reminders": the invoice's reminder state}`` (201). The eligibility rules
  refuse with 400 ``sales.reminder.<reason>`` (paid, disputed, paused…) or
  ``sales.reminder.no_email``. ``sales.invoices.send``.

Refusals: ``400 {code, detail}`` with the ``sales.reminder.*`` / ``sales.dispute.*`` code.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.ledger.models import LedgerError
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .invoices_api import PAGE_SIZE, _invoice, _money, _refused, _uuid, invoice_url
from .models import (
    REMINDER_OFFSET_MAX,
    REMINDER_OFFSET_MIN,
    Invoice,
    ReminderChannelKind,
    ReminderEscalation,
    ReminderLog,
    ReminderLogStatus,
    ReminderSchedule,
    ReminderStep,
)
from .permissions import INVOICES_SEND, INVOICES_VIEW, INVOICES_WRITE
from .reminder_templates import TEMPLATES, ensure_default_schedule, template_for

READ = "accounting.invoice_reminders.read"
WRITE = "accounting.invoice_reminders.write"


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def step_row(step: ReminderStep) -> dict[str, Any]:
    return {
        "id": str(step.public_id),
        "offset_days": step.offset_days,
        "template": step.template,
        "channel": step.channel,
        "min_amount": _money(step.min_amount),
        "escalation": list(step.escalation or []),
        "is_active": step.is_active,
    }


def _steps(schedule: ReminderSchedule) -> list[ReminderStep]:
    return list(
        ReminderStep.objects.filter(schedule=schedule, deleted_at__isnull=True).order_by(
            "offset_days", "channel", "pk"
        )
    )


def schedule_detail(schedule: ReminderSchedule) -> dict[str, Any]:
    return {
        "id": str(schedule.public_id),
        "name": schedule.name,
        "is_active": schedule.is_active,
        "is_default": schedule.is_default,
        "window_start": schedule.window_start.strftime("%H:%M"),
        "window_end": schedule.window_end.strftime("%H:%M"),
        "business_days_only": schedule.business_days_only,
        "daily_cap_per_contact": schedule.daily_cap_per_contact,
        "time_zone": schedule.organisation.time_zone,
        "steps": [step_row(s) for s in _steps(schedule)],
    }


OPTIONS = {
    "templates": list(TEMPLATES),
    "channels": list(ReminderChannelKind.values),
    "escalations": list(ReminderEscalation.values),
    "offset_min": REMINDER_OFFSET_MIN,
    "offset_max": REMINDER_OFFSET_MAX,
}


class StepSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField(required=False, allow_null=True)
    offset_days = serializers.IntegerField(
        min_value=REMINDER_OFFSET_MIN, max_value=REMINDER_OFFSET_MAX
    )
    template = serializers.ChoiceField(choices=list(TEMPLATES), required=False)
    channel = serializers.ChoiceField(
        choices=ReminderChannelKind.choices, default=ReminderChannelKind.EMAIL
    )
    min_amount = serializers.DecimalField(
        max_digits=18, decimal_places=2, min_value=Decimal("0"), default=Decimal("0.00")
    )
    escalation = serializers.ListField(
        child=serializers.ChoiceField(choices=ReminderEscalation.choices),
        required=False,
        default=list,
    )
    is_active = serializers.BooleanField(default=True)


class ScheduleSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200)
    is_active = serializers.BooleanField(default=True)
    is_default = serializers.BooleanField(default=False)
    window_start = serializers.TimeField(default=dt.time(9, 0))
    window_end = serializers.TimeField(default=dt.time(17, 0))
    business_days_only = serializers.BooleanField(default=True)
    daily_cap_per_contact = serializers.IntegerField(min_value=1, max_value=20, default=1)
    steps = StepSerializer(many=True, required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        start = attrs.get("window_start", getattr(self.instance, "window_start", None))
        end = attrs.get("window_end", getattr(self.instance, "window_end", None))
        if start is not None and end is not None and end <= start:
            raise ValidationError({"window_end": [_("Send until must be after send from.")]})
        seen: set[tuple[int, str]] = set()
        for row in attrs.get("steps") or []:
            key = (row["offset_days"], row.get("channel", ReminderChannelKind.EMAIL))
            if key in seen:
                raise ValidationError(
                    {"steps": [_("Two steps can't be on the same day by the same channel.")]}
                )
            seen.add(key)
            actions = row.get("escalation") or []
            if len(set(actions)) != len(actions):
                raise ValidationError({"steps": [_("Each escalation action is listed once.")]})
        return attrs


def _schedule(public_id: Any) -> ReminderSchedule:
    found: ReminderSchedule | None = (
        ReminderSchedule.objects.select_related("organisation")
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no reminder schedule with this id in this organisation."))
    return found


def save_steps(schedule: ReminderSchedule, rows: list[dict[str, Any]], user: Any) -> None:
    """Replace the schedule's steps (module docstring: by day and channel, then by id)."""
    every = list(ReminderStep._base_manager.filter(schedule=schedule))
    by_key = {(s.offset_days, s.channel): s for s in every}
    by_id = {str(s.public_id): s for s in every}
    claimed: set[int] = set()
    plan: list[tuple[ReminderStep, dict[str, Any]]] = []
    rows = [
        {
            "channel": ReminderChannelKind.EMAIL.value,
            "min_amount": Decimal("0.00"),
            "escalation": [],
            "is_active": True,
            **row,
        }
        for row in rows
    ]
    for row in rows:
        step = by_key.get((row["offset_days"], row["channel"]))
        if step is None or step.pk in claimed:
            candidate = by_id.get(str(row.get("id") or ""))
            step = candidate if candidate is not None and candidate.pk not in claimed else None
        if step is not None:
            claimed.add(step.pk)
        plan.append((step, row) if step is not None else (ReminderStep(), row))
    now = timezone.now()
    for step in every:
        if step.pk not in claimed and step.deleted_at is None:
            step.deleted_at = now
            step.save(update_fields=["deleted_at", "updated_at"])
    for step, row in plan:
        if step.pk is None:
            step.organisation = schedule.organisation
            step.schedule = schedule
            step.created_by = _person(user)
        step.offset_days = row["offset_days"]
        step.channel = row["channel"]
        step.template = row.get("template") or template_for(row["offset_days"])
        step.min_amount = row["min_amount"]
        step.escalation = list(row["escalation"])
        step.is_active = row["is_active"]
        step.deleted_at = None
        step.full_clean(exclude=["organisation", "schedule", "created_by"])
        step.save()


SCHEDULE_FIELDS = (
    "name",
    "is_active",
    "is_default",
    "window_start",
    "window_end",
    "business_days_only",
    "daily_cap_per_contact",
)


def _apply_schedule(schedule: ReminderSchedule, values: dict[str, Any], user: Any) -> None:
    try:
        with transaction.atomic():
            if values.get("is_default"):
                ReminderSchedule.objects.filter(is_default=True).exclude(pk=schedule.pk).update(
                    is_default=False
                )
            for name in SCHEDULE_FIELDS:
                if name in values:
                    setattr(schedule, name, values[name])
            schedule.save()
            if "steps" in values:
                save_steps(schedule, values["steps"], user)
    except DjangoValidationError as error:
        from numo9.contacts.api import drf_errors

        raise drf_errors(error, "steps") from None
    except IntegrityError:
        raise ValidationError(
            {"steps": [_("Two steps can't be on the same day by the same channel.")]}
        ) from None


class ReminderView(APIView):
    queryset = ReminderSchedule._base_manager.none()


class ScheduleListView(ReminderView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="reminder_schedules_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        if not ReminderSchedule.objects.filter(deleted_at__isnull=True).exists():
            # Seeded the first time — and off: nothing goes to customers until someone turns
            # reminders on.
            seeded = ensure_default_schedule(organisation)
            seeded.is_active = False
            seeded.save(update_fields=["is_active", "updated_at"])
        rows = ReminderSchedule.objects.filter(deleted_at__isnull=True).select_related(
            "organisation"
        )
        return Response(
            {
                "results": [schedule_detail(s) for s in rows.order_by("-is_default", "name", "pk")],
                "options": OPTIONS,
            }
        )

    @requires_permission(INVOICES_SEND.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="reminder_schedules_create",
        request=ScheduleSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = ScheduleSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        schedule = ReminderSchedule(organisation=current_org(), created_by=_person(request.user))
        _apply_schedule(schedule, dict(incoming.validated_data), request.user)
        return Response(schedule_detail(_schedule(schedule.public_id)), status=201)


class ScheduleDetailView(ReminderView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="reminder_schedules_get", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response({**schedule_detail(_schedule(public_id)), "options": OPTIONS})

    @requires_permission(INVOICES_SEND.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="reminder_schedules_update",
        request=ScheduleSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        schedule = _schedule(public_id)
        incoming = ScheduleSerializer(schedule, data=request.data, partial=True)
        incoming.is_valid(raise_exception=True)
        _apply_schedule(schedule, dict(incoming.validated_data), request.user)
        return Response({**schedule_detail(_schedule(public_id)), "options": OPTIONS})

    @requires_permission(INVOICES_SEND.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="reminder_schedules_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        schedule = _schedule(public_id)
        if schedule.is_default:
            return Response(
                {
                    "code": "sales.reminder.default_schedule",
                    "detail": _("Make another schedule the default before removing this one."),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        schedule.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- preview -----------------------------------------------------------------------------------

SAMPLE_CONTACT = "Sample Customer Ltd."
SAMPLE_NUMBER = "INV-0001"
SAMPLE_AMOUNT = Decimal("1130.00")


def _preview_invoice(ref: str | None) -> Invoice | None:
    from .reminder_runs import OPEN

    rows = Invoice.objects.filter(deleted_at__isnull=True, status__in=OPEN).select_related(
        "contact", "organisation", "current_revision"
    )
    if ref:
        found: Invoice | None = rows.filter(public_id=ref).first()
        if found is None:
            raise NotFound(_("There's no open invoice with this id in this organisation."))
        return found
    latest: Invoice | None = (
        rows.exclude(due_date__isnull=True).order_by("-due_date", "-pk").first()
    )
    return latest


def _sample_context(offset: int, language: str, organisation: Any) -> dict[str, Any]:
    from django.utils import translation

    from numo9.documents.formatting import format_date, format_money

    due = timezone.localdate() + dt.timedelta(days=-offset)
    with translation.override(language):
        return {
            "contact": SAMPLE_CONTACT,
            "number": SAMPLE_NUMBER,
            "amount_due": f"{format_money(SAMPLE_AMOUNT, language)} CAD",
            "due_date": format_date(due, language),
            "days": abs(offset),
            "link": "https://app.numo9.ca/i/sample",
            "organisation": organisation.name,
        }


class PreviewView(ReminderView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="reminders_preview",
        parameters=[
            OpenApiParameter("template", str),
            OpenApiParameter("offset_days", int),
            OpenApiParameter("invoice", OpenApiTypes.UUID),
            OpenApiParameter("language", str, enum=["en-ca", "fr-ca"]),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.notifications.templating import render_email

        from .reminder_runs import view_link
        from .reminder_templates import reminder_context
        from .reminders import eligibility

        query = request.query_params
        raw = str(query.get("offset_days") or "0")
        try:
            offset = int(raw)
        except ValueError:
            raise ValidationError({"offset_days": [_("Use a whole number of days.")]}) from None
        template = query.get("template") or template_for(offset)
        if template not in TEMPLATES:
            raise ValidationError({"template": [_("Choose one of the reminder templates.")]})
        organisation = current_org()
        if organisation is None:
            raise NotFound()
        invoice = _preview_invoice(_uuid(query.get("invoice")) if query.get("invoice") else None)
        language = query.get("language") or ""
        if invoice is not None:
            from numo9.i18n.documents import email_locale

            language = email_locale(invoice.contact, organisation, override=language or None)
            found = eligibility(invoice)
            context = reminder_context(
                invoice,
                offset,
                amount_due=found.amount_due,
                link=view_link(invoice),
                language=language,
            )
        else:
            language = language or str(organisation.locale or "en-ca")
            context = _sample_context(offset, language, organisation)
        email = render_email(template, context, language=language, organisation=organisation)
        return Response(
            {
                "template": template,
                "offset_days": offset,
                "language": email.language,
                "subject": email.subject,
                "text": email.text,
                "html": email.html,
                "sample": invoice is None,
                "invoice": None
                if invoice is None
                else {
                    "id": str(invoice.public_id),
                    "number": context["number"],
                    "customer": invoice.contact.display_name,
                    "url": invoice_url(invoice),
                },
            }
        )


# ---- the log ---------------------------------------------------------------------------------


def log_row(log: ReminderLog) -> dict[str, Any]:
    return {
        "id": str(log.public_id),
        "invoice": {
            "id": str(log.invoice.public_id),
            "number": log.number or log.invoice.number,
            "url": invoice_url(log.invoice),
        },
        "customer": {"id": str(log.contact.public_id), "name": log.contact.display_name},
        "offset_days": log.offset_days,
        "channel": log.channel,
        "template": log.template,
        "scheduled_for": log.scheduled_for.isoformat(),
        "status": log.status,
        "status_label": str(ReminderLogStatus(log.status).label),
        "reason": log.reason,
        "amount_due": _money(log.amount_due),
        "recipients": list(log.recipients or []),
        "escalations": list(log.escalations or []),
        "text": log.text,
        "at": log.created_at.isoformat(),
    }


def _logs() -> Any:
    return ReminderLog.objects.select_related(
        "invoice", "invoice__organisation", "contact"
    ).order_by("-created_at", "-pk")


class LogView(APIView):
    queryset = ReminderLog._base_manager.none()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="reminders_log",
        parameters=[
            OpenApiParameter("invoice", OpenApiTypes.UUID),
            OpenApiParameter("customer", OpenApiTypes.UUID),
            OpenApiParameter("status", str, enum=list(ReminderLogStatus.values)),
            OpenApiParameter("page", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        query = request.query_params
        rows = _logs()
        invoice = _uuid(query.get("invoice"))
        if invoice:
            rows = rows.filter(invoice__public_id=invoice)
        customer = _uuid(query.get("customer"))
        if customer:
            rows = rows.filter(contact__public_id=customer)
        wanted = query.get("status")
        if wanted in ReminderLogStatus.values:
            rows = rows.filter(status=wanted)
        raw = str(query.get("page") or "1")
        page = int(raw) if raw.isdigit() and int(raw) > 0 else 1
        total = rows.count()
        chunk = rows[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // PAGE_SIZE)),
                "results": [log_row(r) for r in chunk],
            }
        )


# ---- one invoice -------------------------------------------------------------------------------


def invoice_reminders(invoice: Invoice) -> dict[str, Any]:
    """The invoice's reminder state, log and steps (module docstring)."""
    from numo9.orgsettings.locks import local_date

    from .reminder_runs import active_schedule, step_day
    from .reminders import eligibility

    found = eligibility(invoice)
    logs = list(_logs().filter(invoice=invoice))
    by_step = {log.step_id: log for log in logs if log.step_id}
    schedule = active_schedule(invoice.organisation)
    today = local_date(invoice.organisation, timezone.now())
    steps: list[dict[str, Any]] = []
    if schedule is not None and invoice.due_date is not None:
        for step in _steps(schedule):
            if not step.is_active:
                continue
            day = step_day(invoice, step)
            log = by_step.get(step.pk)
            steps.append(
                {
                    **step_row(step),
                    "day": day.isoformat(),
                    "state": log.status if log else ("due" if day <= today else "upcoming"),
                    "reason": log.reason if log else "",
                }
            )
    contact = invoice.contact
    return {
        "invoice": {"id": str(invoice.public_id), "number": found.number or invoice.number},
        "paused": invoice.reminders_paused,
        "disputed": invoice.disputed,
        "disputed_at": invoice.disputed_at.isoformat() if invoice.disputed_at else None,
        "dispute_reason": invoice.dispute_reason,
        "opted_out": contact.reminders_opt_out,
        "credit_hold": contact.credit_hold,
        "credit_hold_reason": contact.credit_hold_reason,
        "eligible": found.eligible,
        "reason": found.reason,
        "amount_due": _money(found.amount_due),
        "schedule": None
        if schedule is None
        else {"id": str(schedule.public_id), "name": schedule.name},
        "steps": steps,
        "log": [log_row(log) for log in logs],
    }


class InvoiceRemindersView(APIView):
    queryset = Invoice._base_manager.none()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="invoices_reminders", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(invoice_reminders(_invoice(public_id)))


class PauseSerializer(serializers.Serializer[Any]):
    paused = serializers.BooleanField()


class InvoiceReminderPauseView(APIView):
    queryset = Invoice._base_manager.none()

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoices_reminders_pause",
        request=PauseSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .reminders import set_reminders_paused

        incoming = PauseSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        invoice = _invoice(public_id)
        try:
            set_reminders_paused(invoice, incoming.validated_data["paused"], request.user)
        except LedgerError as error:
            return _refused(error)
        return Response(invoice_reminders(_invoice(public_id)))


class DisputeSerializer(serializers.Serializer[Any]):
    disputed = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True, required=False, default="")


class InvoiceDisputeView(APIView):
    queryset = Invoice._base_manager.none()

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoices_dispute",
        request=DisputeSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .disputes import set_disputed

        incoming = DisputeSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        try:
            set_disputed(_invoice(public_id), data["disputed"], request.user, reason=data["reason"])
        except LedgerError as error:
            return _refused(error)
        return Response(invoice_reminders(_invoice(public_id)))


class ManualReminderSerializer(serializers.Serializer[Any]):
    language = serializers.ChoiceField(
        choices=["en-ca", "fr-ca"], required=False, allow_blank=True, default=""
    )
    dry_run = serializers.BooleanField(required=False, default=False)


class InvoiceReminderSendView(APIView):
    queryset = Invoice._base_manager.none()

    @requires_permission(INVOICES_SEND.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoices_reminders_send",
        request=ManualReminderSerializer,
        responses={200: OpenApiTypes.OBJECT, 201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .reminder_runs import manual_reminder, send_manual_reminder

        incoming = ManualReminderSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        invoice = _invoice(public_id)
        language = data["language"] or None
        if data["dry_run"]:
            planned = manual_reminder(invoice, language)
            return Response(
                {
                    "eligible": planned.found.eligible and bool(planned.recipients),
                    "reason": planned.found.reason or ("" if planned.recipients else "no_email"),
                    "number": planned.found.number or invoice.number,
                    "amount_due": _money(planned.found.amount_due),
                    "template": planned.template,
                    "offset_days": planned.offset_days,
                    "language": planned.language,
                    "to": list(planned.recipients),
                    "subject": planned.subject,
                    "text": planned.text,
                    "html": planned.html,
                }
            )
        try:
            log = send_manual_reminder(invoice, language)
        except LedgerError as error:
            return _refused(error)
        return Response(
            {"log": log_row(log), "reminders": invoice_reminders(_invoice(public_id))},
            status=status.HTTP_201_CREATED,
        )
