"""Projects / engagements (J-01).

``Project`` (J-01-T02) — a job the organisation tracks the profitability of: a kitchen renovation,
a store fit-out, an audit engagement. Projects are part of the Accounting product (gap #51).

- ``code`` — short identifier (``RENO-24``) shown in the line grid and found by the global
  search; unique in the organisation with case ignored among live projects (model check naming
  the project that has it, and a database index); a letter or digit, then letters, digits,
  ``.``, ``_`` or ``-``, at most 20;
- ``name`` and ``description``;
- ``contact`` — the customer the project is for (optional: an internal project has none); a
  contact with the Customer role;
- ``status`` — Active, On hold, Completed or Archived (``ProjectStatus``). A completed project
  takes no new cost or time until it is reopened (J-01-T06, ``numo9.projects.rules``); an
  archived one takes nothing. A project with lines is archived, never deleted;
- ``start_date`` / ``end_date`` — optional; the end is not before the start (database check);
- ``budget_revenue`` / ``budget_cost`` — the budget, 2 decimals, never negative;
- ``target_margin_pct`` — the margin the project should make (−100 … 100, optional): the margin
  health colour compares the actual margin with it;
- ``hourly_rate`` — the project's billing rate per hour for time (optional, never negative): a time
  entry takes its task's rate, else this one, else the person's (J-02-T03).

``ProjectTask`` — a task of a project (demolition, cabinet install): ``name`` (unique in its project
with case ignored among live tasks), ``estimate_hours`` and the hourly ``rate`` (both optional,
never negative) and ``position``. Time entries (J-02) are recorded against tasks.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

#: A project code: a letter or digit, then letters, digits, ".", "_" or "-" (20 at most).
PROJECT_CODE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,19}$"
MONEY_DIGITS = 18
MONEY_PLACES = 2


class ProjectsError(ValidationError):
    """A refused change to a project: ``{field: [error]}``, each error with a stable code
    (``projects.…``)."""

    @classmethod
    def on(cls, field: str, message: Any, code: str) -> ProjectsError:
        return cls({field: ValidationError(message, code=code)})


class ProjectStatus(models.TextChoices):
    ACTIVE = "active", _("Active")
    ON_HOLD = "on_hold", _("On hold")
    COMPLETED = "completed", _("Completed")
    ARCHIVED = "archived", _("Archived")


class Project(AuditedModel, OrgOwnedModel):
    """A project of the organisation (module docstring)."""

    code = models.CharField(_("code"), max_length=20)
    name = models.CharField(_("name"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    contact = models.ForeignKey(
        "contacts.Contact",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="projects",
        verbose_name=_("customer"),
    )
    status = models.CharField(
        _("status"), max_length=10, choices=ProjectStatus.choices, default=ProjectStatus.ACTIVE
    )
    start_date = models.DateField(_("start date"), null=True, blank=True)
    end_date = models.DateField(_("end date"), null=True, blank=True)
    budget_revenue = models.DecimalField(
        _("budgeted revenue"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        default=Decimal("0.00"),
    )
    budget_cost = models.DecimalField(
        _("budgeted cost"),
        max_digits=MONEY_DIGITS,
        decimal_places=MONEY_PLACES,
        default=Decimal("0.00"),
    )
    target_margin_pct = models.DecimalField(
        _("target margin %"), max_digits=5, decimal_places=2, null=True, blank=True
    )
    hourly_rate = models.DecimalField(
        _("hourly rate"), max_digits=MONEY_DIGITS, decimal_places=4, null=True, blank=True
    )

    class Meta:
        ordering = ("code",)
        verbose_name = _("project")
        verbose_name_plural = _("projects")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("code"),
                condition=models.Q(deleted_at__isnull=True),
                name="projects_project_code_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(code__regex=PROJECT_CODE_PATTERN),
                name="projects_project_code_format",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=ProjectStatus.values),
                name="projects_project_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(start_date__isnull=True)
                | models.Q(end_date__isnull=True)
                | models.Q(end_date__gte=models.F("start_date")),
                name="projects_project_dates_ordered",
            ),
            models.CheckConstraint(
                condition=models.Q(budget_revenue__gte=0, budget_cost__gte=0),
                name="projects_project_budget_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(target_margin_pct__isnull=True)
                | models.Q(target_margin_pct__gte=-100, target_margin_pct__lte=100),
                name="projects_project_target_margin_range",
            ),
            models.CheckConstraint(
                condition=models.Q(hourly_rate__isnull=True) | models.Q(hourly_rate__gte=0),
                name="projects_project_rate_not_negative",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("organisation", "status"), name="projects_project_status_idx"),
            models.Index(fields=("organisation", "contact"), name="projects_project_contact_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.code} · {self.name}"

    def audit_label(self) -> str:
        return str(self)

    @property
    def is_closed_to_costs(self) -> bool:
        """Completed or archived: new cost and time are refused (J-01-T06)."""
        return self.status in (ProjectStatus.COMPLETED, ProjectStatus.ARCHIVED)

    def normalise(self) -> None:
        self.code = (self.code or "").strip()
        self.name = " ".join((self.name or "").split())

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        if not re.match(PROJECT_CODE_PATTERN, self.code):
            refuse(
                "code",
                _(
                    "Use a short code without spaces that starts with a letter or a digit, "
                    "e.g. RENO-24 (20 characters at most)."
                ),
                "projects.project.code",
            )
        else:
            taken = (
                Project._base_manager.filter(
                    organisation_id=self.organisation_id,
                    code__iexact=self.code,
                    deleted_at__isnull=True,
                )
                .exclude(pk=self.pk)
                .first()
            )
            if taken is not None:
                refuse(
                    "code",
                    _("The code %(code)s is already used by the project %(name)s.")
                    % {"code": self.code, "name": taken.name},
                    "projects.project.code_taken",
                )
        if not self.name:
            refuse("name", _("Give the project a name."), "projects.project.name_required")
        if self.status not in ProjectStatus.values:
            refuse(
                "status",
                _("Choose a status: active, on hold, completed or archived."),
                "projects.project.status",
            )
        if self.start_date and self.end_date and self.end_date < self.start_date:
            refuse(
                "end_date",
                _("The end date is before the start date."),
                "projects.project.dates",
            )
        for field in ("budget_revenue", "budget_cost"):
            value = getattr(self, field)
            if value is not None and Decimal(value) < 0:
                refuse(field, _("Enter a budget of zero or more."), "projects.project.budget")
        if self.hourly_rate is not None and Decimal(self.hourly_rate) < 0:
            refuse("hourly_rate", _("Enter a rate of zero or more."), "projects.project.rate")
        pct = self.target_margin_pct
        if pct is not None and not Decimal(-100) <= Decimal(pct) <= Decimal(100):
            refuse(
                "target_margin_pct",
                _("Enter a target margin between -100 % and 100 %."),
                "projects.project.target_margin",
            )
        contact = self.contact if self.contact_id is not None else None
        if contact is not None:
            if contact.organisation_id != self.organisation_id:  # pragma: no cover — scoped
                refuse("contact", _("That contact doesn't exist."), "projects.project.contact")
            elif not contact.is_customer:
                refuse(
                    "contact",
                    _(
                        "%(name)s isn't a customer. Add the Customer role to the contact, or "
                        "choose a customer."
                    )
                    % {"name": contact.display_name},
                    "projects.project.contact_not_customer",
                )
        if errors:
            raise ProjectsError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalise()
        update_fields = kwargs.get("update_fields")
        if update_fields is None or set(update_fields) - {"updated_at", "deleted_at"}:
            self.clean()
        super().save(*args, **kwargs)


class ProjectTask(AuditedModel, OrgOwnedModel):
    """A task of a project with its estimate and hourly rate (module docstring)."""

    project = models.ForeignKey(
        Project, on_delete=models.PROTECT, related_name="tasks", verbose_name=_("project")
    )
    name = models.CharField(_("name"), max_length=200)
    estimate_hours = models.DecimalField(
        _("estimate (hours)"), max_digits=9, decimal_places=2, null=True, blank=True
    )
    rate = models.DecimalField(
        _("hourly rate"), max_digits=MONEY_DIGITS, decimal_places=4, null=True, blank=True
    )
    position = models.PositiveIntegerField(_("position"), default=0)

    class Meta:
        ordering = ("project", "position", "id")
        verbose_name = _("project task")
        verbose_name_plural = _("project tasks")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "project",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="projects_task_name_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(estimate_hours__isnull=True) | models.Q(estimate_hours__gte=0),
                name="projects_task_estimate_not_negative",
            ),
            models.CheckConstraint(
                condition=models.Q(rate__isnull=True) | models.Q(rate__gte=0),
                name="projects_task_rate_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def audit_label(self) -> str:
        return f"{self.project.code} · {self.name}" if self.project_id else self.name

    @property
    def project_public_id(self) -> Any:
        """The project's public id (the task routes are nested under it)."""
        return self.project.public_id

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}

        def refuse(field: str, message: Any, code: str) -> None:
            errors.setdefault(field, []).append(ValidationError(message, code=code))

        self.name = " ".join((self.name or "").split())
        if not self.name:
            refuse("name", _("Give the task a name."), "projects.task.name_required")
        elif self.project_id is not None:
            taken = (
                ProjectTask._base_manager.filter(
                    project_id=self.project_id, name__iexact=self.name, deleted_at__isnull=True
                )
                .exclude(pk=self.pk)
                .exists()
            )
            if taken:
                refuse(
                    "name",
                    _("The project already has a task called %(name)s.") % {"name": self.name},
                    "projects.task.name_taken",
                )
        for field, message in (
            ("estimate_hours", _("Enter an estimate of zero hours or more.")),
            ("rate", _("Enter a rate of zero or more.")),
        ):
            value = getattr(self, field)
            if value is not None and Decimal(value) < 0:
                refuse(field, message, f"projects.task.{field}")
        if errors:
            raise ProjectsError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.project_id is not None and not self.organisation_id:
            self.organisation_id = self.project.organisation_id
        update_fields = kwargs.get("update_fields")
        if update_fields is None or set(update_fields) - {"updated_at", "deleted_at", "position"}:
            self.clean()
        super().save(*args, **kwargs)
