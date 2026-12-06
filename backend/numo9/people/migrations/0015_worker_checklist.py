"""Worker onboarding / offboarding checklists and items (M-04-T03): once per worker, kind and
anchor date; required items never skipped; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0014_checklist_template"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="WorkerChecklist",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "public_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        unique=True,
                        verbose_name="public ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, editable=False, null=True, verbose_name="deleted at"
                    ),
                ),
                (
                    "kind",
                    models.CharField(
                        choices=[
                            ("onboarding", "Onboarding"),
                            ("offboarding", "Offboarding"),
                        ],
                        max_length=12,
                        verbose_name="kind",
                    ),
                ),
                ("name", models.CharField(max_length=120, verbose_name="name")),
                (
                    "anchor_date",
                    models.DateField(
                        help_text="The hire date (onboarding) or the last day (offboarding).",
                        verbose_name="anchor date",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[("open", "Open"), ("complete", "Complete")],
                        default="open",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "completed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="completed at"),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="created by",
                    ),
                ),
                (
                    "organisation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="%(app_label)s_%(class)s_set",
                        to="tenancy.organisation",
                        verbose_name="organisation",
                    ),
                ),
                (
                    "template",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="checklists",
                        to="people.checklisttemplate",
                        verbose_name="checklist template",
                    ),
                ),
                (
                    "worker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="checklists",
                        to="people.worker",
                        verbose_name="worker",
                    ),
                ),
            ],
            options={
                "verbose_name": "worker checklist",
                "verbose_name_plural": "worker checklists",
                "ordering": ("worker", "-anchor_date"),
            },
        ),
        migrations.CreateModel(
            name="WorkerChecklistItem",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "public_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        unique=True,
                        verbose_name="public ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, editable=False, null=True, verbose_name="deleted at"
                    ),
                ),
                ("code", models.SlugField(max_length=40, verbose_name="code")),
                (
                    "position",
                    models.PositiveSmallIntegerField(default=0, verbose_name="position"),
                ),
                ("title", models.CharField(max_length=200, verbose_name="title")),
                (
                    "description",
                    models.TextField(blank=True, verbose_name="description"),
                ),
                (
                    "owner_role",
                    models.CharField(
                        choices=[
                            ("hr", "HR"),
                            ("payroll", "Payroll"),
                            ("manager", "Manager"),
                            ("employee", "Employee"),
                            ("it", "IT"),
                        ],
                        max_length=10,
                        verbose_name="owner",
                    ),
                ),
                (
                    "required",
                    models.BooleanField(default=False, verbose_name="required"),
                ),
                ("due_date", models.DateField(verbose_name="due date")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("open", "Open"),
                            ("done", "Done"),
                            ("skipped", "Skipped"),
                        ],
                        default="open",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "note",
                    models.CharField(blank=True, max_length=1000, verbose_name="note"),
                ),
                (
                    "completed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="completed at"),
                ),
                (
                    "checklist",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="items",
                        to="people.workerchecklist",
                        verbose_name="worker checklist",
                    ),
                ),
                (
                    "completed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="completed by",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="created by",
                    ),
                ),
                (
                    "organisation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="%(app_label)s_%(class)s_set",
                        to="tenancy.organisation",
                        verbose_name="organisation",
                    ),
                ),
                (
                    "task",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to="people.checklisttask",
                        verbose_name="checklist task",
                    ),
                ),
            ],
            options={
                "verbose_name": "checklist item",
                "verbose_name_plural": "checklist items",
                "ordering": ("checklist", "position", "id"),
            },
        ),
        migrations.AddConstraint(
            model_name="workerchecklist",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("worker", "kind", "anchor_date"),
                name="people_worker_checklist_once",
            ),
        ),
        migrations.AddConstraint(
            model_name="workerchecklist",
            constraint=models.CheckConstraint(
                condition=models.Q(("kind__in", ["onboarding", "offboarding"])),
                name="people_worker_checklist_kind_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="workerchecklist",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["open", "complete"])),
                name="people_worker_checklist_status_valid",
            ),
        ),
        migrations.AddIndex(
            model_name="workerchecklistitem",
            index=models.Index(
                fields=["organisation", "owner_role", "status", "due_date"],
                name="people_checklist_item_todo",
            ),
        ),
        migrations.AddConstraint(
            model_name="workerchecklistitem",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("checklist", "code"),
                name="people_checklist_item_code",
            ),
        ),
        migrations.AddConstraint(
            model_name="workerchecklistitem",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["open", "done", "skipped"])),
                name="people_checklist_item_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="workerchecklistitem",
            constraint=models.CheckConstraint(
                condition=models.Q(("required", True), ("status", "skipped"), _negated=True),
                name="people_checklist_item_required_not_skipped",
            ),
        ),
        EnableOrgRLS("people_workerchecklist"),
        EnableOrgRLS("people_workerchecklistitem"),
    ]
