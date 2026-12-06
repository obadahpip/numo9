"""ROE reminders (N-09-T07): one row per worker, interruption date and milestone (due /
overdue) — the hourly job sends each once; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0017_td1_claim"),
        ("roe", "0002_seed_roe_reference"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ROEReminder",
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
                    "interruption_on",
                    models.DateField(verbose_name="interruption of earnings"),
                ),
                ("due_on", models.DateField(verbose_name="due date")),
                (
                    "milestone",
                    models.CharField(
                        choices=[("due", "ROE due"), ("overdue", "ROE overdue")],
                        max_length=8,
                        verbose_name="milestone",
                    ),
                ),
                (
                    "sent_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="sent at"),
                ),
                (
                    "recipients",
                    models.PositiveSmallIntegerField(default=0, verbose_name="recipients"),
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
                    "roe",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="reminders",
                        to="roe.roe",
                        verbose_name="ROE",
                    ),
                ),
                (
                    "worker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="people.worker",
                        verbose_name="worker",
                    ),
                ),
            ],
            options={
                "verbose_name": "ROE reminder",
                "verbose_name_plural": "ROE reminders",
                "ordering": ("worker", "interruption_on", "milestone"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("worker", "interruption_on", "milestone"),
                        name="roe_reminder_once",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("milestone__in", ["due", "overdue"])),
                        name="roe_reminder_milestone_valid",
                    ),
                ],
            },
        ),
        EnableOrgRLS("roe_roereminder"),
    ]
