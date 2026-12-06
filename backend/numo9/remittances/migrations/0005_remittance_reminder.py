"""Remittance reminders (N-07-T08): one row per remittance and milestone (7, 3, 1 days before the
due date, 0 = overdue notice) — the job sends each once; forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("remittances", "0004_remittance"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="RemittanceReminder",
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
                    "milestone",
                    models.PositiveSmallIntegerField(verbose_name="days before the due date"),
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
                    "remittance",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="reminders",
                        to="remittances.remittance",
                        verbose_name="remittance",
                    ),
                ),
            ],
            options={
                "verbose_name": "remittance reminder",
                "verbose_name_plural": "remittance reminders",
                "ordering": ("remittance", "-milestone"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("remittance", "milestone"),
                        name="remittances_reminder_once",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("milestone__in", (7, 3, 1, 0))),
                        name="remittances_reminder_milestone",
                    ),
                ],
            },
        ),
        EnableOrgRLS("remittances_remittancereminder"),
    ]
