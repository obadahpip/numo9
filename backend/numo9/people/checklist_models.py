"""Onboarding / offboarding checklists (M-04).

``ChecklistTemplate`` (M-04-T02) — an organisation's list of tasks for one kind of event:
**onboarding** (anchored on the hire date) or **offboarding** (anchored on the last day of work).
Every organisation gets the two default templates of ``data/checklist_templates.json`` on first
use (``numo9.people.checklists.ensure_default_templates``) and edits its own copies; at most one
live default per kind.

``ChecklistTask`` — one task of a template: stable ``code``, ``position``, ``title``,
``description``, ``owner_role`` (HR, payroll, manager, employee, IT), ``due_offset_days`` (calendar
days from the anchor date, −90 … 365; negative = before the last day) and ``required`` (required
tasks gate the checklist's completion).

Worker checklists created from a template copy its tasks (M-04-T03), so editing a template never
changes checklists already created.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

OFFSET_MIN = -90
OFFSET_MAX = 365


class ChecklistKind(models.TextChoices):
    ONBOARDING = "onboarding", _("Onboarding")
    OFFBOARDING = "offboarding", _("Offboarding")


class OwnerRole(models.TextChoices):
    HR = "hr", _("HR")
    PAYROLL = "payroll", _("Payroll")
    MANAGER = "manager", _("Manager")
    EMPLOYEE = "employee", _("Employee")
    IT = "it", _("IT")


class ChecklistTemplate(AuditedModel, OrgOwnedModel):
    """An organisation's onboarding or offboarding task list (module docstring)."""

    kind = models.CharField(_("kind"), max_length=12, choices=ChecklistKind.choices)
    code = models.SlugField(
        _("code"),
        max_length=40,
        blank=True,
        help_text=_("Set on the seeded default templates, e.g. standard_onboarding."),
    )
    name = models.CharField(_("name"), max_length=120)
    description = models.CharField(_("description"), max_length=500, blank=True)
    is_default = models.BooleanField(
        _("default"), default=False, help_text=_("Used automatically on hire or termination.")
    )
    active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("kind", "name")
        verbose_name = _("checklist template")
        verbose_name_plural = _("checklist templates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(kind__in=ChecklistKind.values),
                name="people_checklist_template_kind_valid",
            ),
            models.UniqueConstraint(
                "organisation",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="people_checklist_template_name",
            ),
            models.UniqueConstraint(
                fields=("organisation", "kind"),
                condition=models.Q(is_default=True, deleted_at__isnull=True),
                name="people_checklist_template_one_default",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        self.name = " ".join((self.name or "").split())
        if not self.name:
            errors.setdefault("name", []).append(
                ValidationError(_("Give the template a name."), code="people.checklist.name")
            )
        others = ChecklistTemplate.objects.filter(
            organisation_id=self.organisation_id, deleted_at__isnull=True
        ).exclude(pk=self.pk)
        if self.name and others.filter(name__iexact=self.name).exists():
            errors.setdefault("name", []).append(
                ValidationError(
                    _("There is already a checklist template called %(name)s."),
                    code="people.checklist.name_taken",
                    params={"name": self.name},
                )
            )
        if self.is_default and others.filter(kind=self.kind, is_default=True).exists():
            errors.setdefault("is_default", []).append(
                ValidationError(
                    _("Another %(kind)s template is the default: unset it first."),
                    code="people.checklist.default_taken",
                    params={"kind": ChecklistKind(self.kind).label.lower()},
                )
            )
        if errors:
            raise ValidationError(errors)

    def live_tasks(self) -> models.QuerySet[ChecklistTask]:
        return self.tasks.filter(deleted_at__isnull=True).order_by("position", "id")


class ChecklistTask(AuditedModel, OrgOwnedModel):
    """One task of a checklist template (module docstring)."""

    template = models.ForeignKey(
        ChecklistTemplate,
        on_delete=models.PROTECT,
        related_name="tasks",
        verbose_name=_("checklist template"),
    )
    code = models.SlugField(_("code"), max_length=40)
    position = models.PositiveSmallIntegerField(_("position"), default=0)
    title = models.CharField(_("title"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    owner_role = models.CharField(_("owner"), max_length=10, choices=OwnerRole.choices)
    due_offset_days = models.SmallIntegerField(
        _("due (days from the anchor date)"),
        default=0,
        help_text=_("Calendar days from the hire date or the last day; negative = before."),
    )
    required = models.BooleanField(_("required"), default=False)

    class Meta:
        ordering = ("template", "position", "id")
        verbose_name = _("checklist task")
        verbose_name_plural = _("checklist tasks")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("template", "code"),
                condition=models.Q(deleted_at__isnull=True),
                name="people_checklist_task_code",
            ),
            models.CheckConstraint(
                condition=models.Q(owner_role__in=OwnerRole.values),
                name="people_checklist_task_owner_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(due_offset_days__gte=OFFSET_MIN)
                & models.Q(due_offset_days__lte=OFFSET_MAX),
                name="people_checklist_task_offset",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str, **params: Any) -> None:
            errors.setdefault(field, []).append(
                ValidationError(message, code=code, params=params or None)
            )

        self.title = " ".join((self.title or "").split())
        if not self.title:
            refuse("title", _("Give the task a title."), "people.checklist.title")
        if self.due_offset_days is not None and not (
            OFFSET_MIN <= self.due_offset_days <= OFFSET_MAX
        ):
            refuse(
                "due_offset_days",
                _("Use %(min)s to %(max)s days from the anchor date."),
                "people.checklist.offset",
                min=OFFSET_MIN,
                max=OFFSET_MAX,
            )
        if self.template_id and self.template.organisation_id != self.organisation_id:
            refuse(
                "template",
                _("Choose a template of this organisation."),
                "people.checklist.template",
            )
        if self.template_id and self.code:
            taken = (
                ChecklistTask.objects.filter(
                    template_id=self.template_id, code=self.code, deleted_at__isnull=True
                )
                .exclude(pk=self.pk)
                .exists()
            )
            if taken:
                refuse(
                    "code",
                    _("This template already has a task with the code %(task)s."),
                    "people.checklist.code_taken",
                    task=self.code,
                )
        if errors:
            raise ValidationError(errors)


# ---- Worker checklists (M-04-T03) ---------------------------------------------------------------


class ChecklistStatus(models.TextChoices):
    OPEN = "open", _("Open")
    COMPLETE = "complete", _("Complete")


class ItemStatus(models.TextChoices):
    OPEN = "open", _("Open")
    DONE = "done", _("Done")
    SKIPPED = "skipped", _("Skipped")


class WorkerChecklist(AuditedModel, OrgOwnedModel):
    """A worker's onboarding or offboarding checklist (M-04-T03): created from the default
    template when the worker is hired (activation, rehire) or terminated, **once per event** —
    one live checklist per worker, kind and anchor date (the hire date or the last day). Its items
    are copies of the template's tasks, so later template edits don't change it. ``complete``
    when every required item is done."""

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="checklists",
        verbose_name=_("worker"),
    )
    template = models.ForeignKey(
        ChecklistTemplate,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="checklists",
        verbose_name=_("checklist template"),
    )
    kind = models.CharField(_("kind"), max_length=12, choices=ChecklistKind.choices)
    name = models.CharField(_("name"), max_length=120)
    anchor_date = models.DateField(
        _("anchor date"), help_text=_("The hire date (onboarding) or the last day (offboarding).")
    )
    status = models.CharField(
        _("status"), max_length=10, choices=ChecklistStatus.choices, default=ChecklistStatus.OPEN
    )
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)

    class Meta:
        ordering = ("worker", "-anchor_date")
        verbose_name = _("worker checklist")
        verbose_name_plural = _("worker checklists")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("worker", "kind", "anchor_date"),
                condition=models.Q(deleted_at__isnull=True),
                name="people_worker_checklist_once",
            ),
            models.CheckConstraint(
                condition=models.Q(kind__in=ChecklistKind.values),
                name="people_worker_checklist_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ChecklistStatus.values),
                name="people_worker_checklist_status_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} — {self.anchor_date.isoformat()}"


class WorkerChecklistItem(AuditedModel, OrgOwnedModel):
    """One task of a worker checklist: a copy of the template task with its due date (anchor
    date + offset), then done or skipped (a skip needs a note; required items can't be skipped)
    by a user, with the note (scrubbed) — reopened when needed; every change is audited."""

    checklist = models.ForeignKey(
        WorkerChecklist,
        on_delete=models.PROTECT,
        related_name="items",
        verbose_name=_("worker checklist"),
    )
    task = models.ForeignKey(
        ChecklistTask,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("checklist task"),
    )
    code = models.SlugField(_("code"), max_length=40)
    position = models.PositiveSmallIntegerField(_("position"), default=0)
    title = models.CharField(_("title"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    owner_role = models.CharField(_("owner"), max_length=10, choices=OwnerRole.choices)
    required = models.BooleanField(_("required"), default=False)
    due_date = models.DateField(_("due date"))
    status = models.CharField(
        _("status"), max_length=10, choices=ItemStatus.choices, default=ItemStatus.OPEN
    )
    note = models.CharField(_("note"), max_length=1000, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("completed by"),
    )
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)

    audit_scrub_text: ClassVar[bool] = True

    class Meta:
        ordering = ("checklist", "position", "id")
        verbose_name = _("checklist item")
        verbose_name_plural = _("checklist items")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("checklist", "code"),
                condition=models.Q(deleted_at__isnull=True),
                name="people_checklist_item_code",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ItemStatus.values),
                name="people_checklist_item_status_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=ItemStatus.SKIPPED, required=True),
                name="people_checklist_item_required_not_skipped",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "owner_role", "status", "due_date"),
                name="people_checklist_item_todo",
            ),
        ]

    def __str__(self) -> str:
        return self.title
