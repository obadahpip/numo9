"""The bank-file route (P-06-T11): the route's file format and EFT originator; the bill-payment
files built per payment (CPA 005 in the N-06 EFT store or CSV in Documents); forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("eft", "0003_eft_file"),
        ("files", "0002_inbound_address"),
        ("taxproviders", "0003_stub_provider"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="taxpaymentrouteconfig",
            name="bank_file_format",
            field=models.CharField(
                choices=[
                    ("cpa005", "CPA 005 credit file"),
                    ("csv", "Bank bulk bill-payment CSV"),
                ],
                default="cpa005",
                max_length=8,
                verbose_name="bank file format",
            ),
        ),
        migrations.AddField(
            model_name="taxpaymentrouteconfig",
            name="bank_file_originator",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="+",
                to="eft.eftoriginator",
                verbose_name="EFT originator for the bank file",
            ),
        ),
        migrations.CreateModel(
            name="BankBillPaymentFile",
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
                    "ref",
                    models.CharField(max_length=40, unique=True, verbose_name="reference"),
                ),
                (
                    "idempotency_key",
                    models.CharField(max_length=120, verbose_name="idempotency key"),
                ),
                (
                    "request_hash",
                    models.CharField(max_length=64, verbose_name="request hash"),
                ),
                (
                    "obligation_ref",
                    models.CharField(blank=True, max_length=120, verbose_name="obligation"),
                ),
                ("agency", models.CharField(max_length=3, verbose_name="agency")),
                (
                    "program_account",
                    models.CharField(max_length=20, verbose_name="program account"),
                ),
                (
                    "period_end",
                    models.DateField(blank=True, null=True, verbose_name="period end"),
                ),
                ("amount_cents", models.BigIntegerField(verbose_name="amount (cents)")),
                (
                    "format",
                    models.CharField(
                        choices=[
                            ("cpa005", "CPA 005 credit file"),
                            ("csv", "Bank bulk bill-payment CSV"),
                        ],
                        max_length=8,
                        verbose_name="format",
                    ),
                ),
                (
                    "raw_status",
                    models.CharField(
                        choices=[
                            ("file_ready", "File ready"),
                            ("downloaded", "Downloaded — upload it to your bank"),
                            ("bank_processed", "Processed by the bank"),
                            ("bank_rejected", "Rejected by the bank"),
                            ("withdrawn", "Withdrawn"),
                        ],
                        default="file_ready",
                        max_length=16,
                        verbose_name="status",
                    ),
                ),
                (
                    "file_name",
                    models.CharField(max_length=120, verbose_name="file name"),
                ),
                ("sha256", models.CharField(max_length=64, verbose_name="SHA-256")),
                (
                    "downloaded_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="downloaded at"),
                ),
                (
                    "confirmed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="confirmed at"),
                ),
                (
                    "confirmation_no",
                    models.CharField(blank=True, max_length=40, verbose_name="confirmation number"),
                ),
                (
                    "failure_reason",
                    models.CharField(blank=True, max_length=200, verbose_name="failure reason"),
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
                    "document",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="files.document",
                        verbose_name="document",
                    ),
                ),
                (
                    "eft_file",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="eft.eftfile",
                        verbose_name="CPA 005 file",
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
            ],
            options={
                "verbose_name": "bank bill-payment file",
                "verbose_name_plural": "bank bill-payment files",
                "ordering": ("-created_at", "-id"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("organisation", "idempotency_key"),
                        name="taxproviders_bankfile_key",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("amount_cents__gt", 0)),
                        name="taxproviders_bankfile_amount",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "raw_status__in",
                                [
                                    "file_ready",
                                    "downloaded",
                                    "bank_processed",
                                    "bank_rejected",
                                    "withdrawn",
                                ],
                            )
                        ),
                        name="taxproviders_bankfile_status_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("eft_file__isnull", False),
                            ("document__isnull", False),
                            _connector="OR",
                        ),
                        name="taxproviders_bankfile_stored",
                    ),
                ],
            },
        ),
        EnableOrgRLS("taxproviders_bankbillpaymentfile"),
    ]
