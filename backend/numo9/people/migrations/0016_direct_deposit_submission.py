"""Direct-deposit submissions (M-04-T07): bank numbers encrypted (S-03 EncryptedField), one
pending per worker, rejection needs a reason, forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

import numo9.security.fields
from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0015_worker_checklist"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DirectDepositSubmission",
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
                    "bank_institution",
                    numo9.security.fields.EncryptedField(
                        blank=True, max_length=3, verbose_name="bank institution number"
                    ),
                ),
                (
                    "bank_transit",
                    numo9.security.fields.EncryptedField(
                        blank=True, max_length=5, verbose_name="bank transit number"
                    ),
                ),
                (
                    "bank_account",
                    numo9.security.fields.EncryptedField(
                        blank=True, max_length=12, verbose_name="bank account number"
                    ),
                ),
                (
                    "account_last4",
                    models.CharField(
                        blank=True,
                        max_length=4,
                        verbose_name="account last four digits",
                    ),
                ),
                (
                    "source",
                    models.CharField(
                        choices=[
                            ("self_service", "Self-service"),
                            ("hr", "HR or payroll"),
                        ],
                        max_length=14,
                        verbose_name="source",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("pending", "Pending verification"),
                            ("verified", "Verified"),
                            ("rejected", "Rejected"),
                            ("superseded", "Superseded"),
                        ],
                        default="pending",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "reviewed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="reviewed at"),
                ),
                (
                    "rejection_reason",
                    models.CharField(blank=True, max_length=300, verbose_name="rejection reason"),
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
                    "reviewed_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="reviewed by",
                    ),
                ),
                (
                    "submitted_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="submitted by",
                    ),
                ),
                (
                    "worker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="direct_deposit_submissions",
                        to="people.worker",
                        verbose_name="worker",
                    ),
                ),
            ],
            options={
                "verbose_name": "direct-deposit submission",
                "verbose_name_plural": "direct-deposit submissions",
                "ordering": ("worker", "-created_at"),
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True), ("status", "pending")),
                        fields=("worker",),
                        name="people_direct_deposit_one_pending",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "status__in",
                                ["pending", "verified", "rejected", "superseded"],
                            )
                        ),
                        name="people_direct_deposit_status_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("source__in", ["self_service", "hr"])),
                        name="people_direct_deposit_source_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("status", "rejected"), _negated=True),
                            models.Q(("rejection_reason", ""), _negated=True),
                            _connector="OR",
                        ),
                        name="people_direct_deposit_rejection_reason",
                    ),
                ],
            },
        ),
        EnableOrgRLS("people_directdepositsubmission"),
    ]
