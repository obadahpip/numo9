"""Loan schedule versions and lines (FN-02-T03, ADR-0010 §5).

``finance_loanscheduleline`` is partition-ready (0009 hash-partitions it by organisation like the
journal lines): primary key ``(organisation_id, id)``, ``id`` from the sequence
``finance_loanscheduleline_id_seq`` (created first, then owned by the column). Both tables get
forced row-level security. Posted lines are immutable at the database: the row trigger
``finance_loanscheduleline_posted_immutable`` (``BEFORE UPDATE OR DELETE``) refuses any change
to, or deletion of, a line stored as posted with ``insufficient_privilege`` (raw SQL, bulk
``update()`` and superusers included); scheduled → posted stays allowed (FN-03 posts lines).
The SQL steps run on PostgreSQL only.
"""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.audit.pg import PostgresOnly
from numo9.tenancy.rls import EnableOrgRLS

POSTED_IMMUTABLE = """
CREATE FUNCTION finance_loanscheduleline_refuse_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status = 'posted' THEN
        RAISE EXCEPTION 'schedule line % (payment %) is posted: % is not allowed',
                OLD.id, OLD.n, TG_OP
            USING ERRCODE = 'insufficient_privilege',
                  HINT = 'Posted schedule lines are immutable: reverse the journal, then '
                         'recalculate (ADR-0010).';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER finance_loanscheduleline_posted_immutable
    BEFORE UPDATE OR DELETE ON finance_loanscheduleline
    FOR EACH ROW EXECUTE FUNCTION finance_loanscheduleline_refuse_change();
"""

POSTED_IMMUTABLE_REVERSE = """
DROP TRIGGER IF EXISTS finance_loanscheduleline_posted_immutable ON finance_loanscheduleline;
DROP FUNCTION IF EXISTS finance_loanscheduleline_refuse_change();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0007_loan_financed_asset_ref"),
        ("ledger", "0026_account_require_project"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        PostgresOnly(
            sql="CREATE SEQUENCE finance_loanscheduleline_id_seq AS bigint",
            reverse_sql="DROP SEQUENCE IF EXISTS finance_loanscheduleline_id_seq",
        ),
        migrations.CreateModel(
            name="LoanScheduleVersion",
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
                ("version", models.PositiveIntegerField(verbose_name="version")),
                ("reason", models.CharField(max_length=500, verbose_name="reason")),
                ("active", models.BooleanField(default=True, verbose_name="active")),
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
                    "loan",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="schedule_versions",
                        to="finance.loan",
                        verbose_name="loan",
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
                "verbose_name": "loan schedule version",
                "verbose_name_plural": "loan schedule versions",
                "ordering": ("loan", "version"),
            },
        ),
        migrations.CreateModel(
            name="LoanScheduleLine",
            fields=[
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "pk",
                    models.CompositePrimaryKey(
                        "organisation",
                        "id",
                        blank=True,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "id",
                    models.BigIntegerField(
                        db_default=models.Func(
                            models.Value("finance_loanscheduleline_id_seq"),
                            function="nextval",
                        ),
                        editable=False,
                        verbose_name="line ID",
                    ),
                ),
                ("n", models.PositiveSmallIntegerField(verbose_name="payment number")),
                ("due", models.DateField(verbose_name="due date")),
                ("date", models.DateField(verbose_name="payment date")),
                (
                    "opening",
                    models.DecimalField(
                        decimal_places=2, max_digits=18, verbose_name="opening balance"
                    ),
                ),
                (
                    "payment",
                    models.DecimalField(decimal_places=2, max_digits=18, verbose_name="payment"),
                ),
                (
                    "interest",
                    models.DecimalField(decimal_places=2, max_digits=18, verbose_name="interest"),
                ),
                (
                    "principal",
                    models.DecimalField(decimal_places=2, max_digits=18, verbose_name="principal"),
                ),
                (
                    "closing",
                    models.DecimalField(
                        decimal_places=2, max_digits=18, verbose_name="closing balance"
                    ),
                ),
                (
                    "cumulative_interest",
                    models.DecimalField(
                        decimal_places=2,
                        max_digits=18,
                        verbose_name="cumulative interest",
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("scheduled", "Scheduled"),
                            ("posted", "Posted"),
                            ("skipped", "Skipped"),
                        ],
                        default="scheduled",
                        max_length=10,
                        verbose_name="status",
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
                    "posted_journal",
                    models.ForeignKey(
                        blank=True,
                        db_index=False,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="ledger.journalentry",
                        verbose_name="posted journal",
                    ),
                ),
                (
                    "version",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="lines",
                        to="finance.loanscheduleversion",
                        verbose_name="schedule version",
                    ),
                ),
            ],
            options={
                "verbose_name": "loan schedule line",
                "verbose_name_plural": "loan schedule lines",
                "ordering": ("version_id", "n"),
            },
        ),
        migrations.AddConstraint(
            model_name="loanscheduleversion",
            constraint=models.UniqueConstraint(
                fields=("loan", "version"), name="finance_schedule_version_unique"
            ),
        ),
        migrations.AddConstraint(
            model_name="loanscheduleversion",
            constraint=models.UniqueConstraint(
                condition=models.Q(("active", True)),
                fields=("loan",),
                name="finance_schedule_one_active",
            ),
        ),
        migrations.AddConstraint(
            model_name="loanscheduleversion",
            constraint=models.CheckConstraint(
                condition=models.Q(("version__gte", 1)),
                name="finance_schedule_version_positive",
            ),
        ),
        migrations.AddConstraint(
            model_name="loanscheduleversion",
            constraint=models.CheckConstraint(
                condition=models.Q(("reason", ""), _negated=True),
                name="finance_schedule_version_reason",
            ),
        ),
        migrations.AddIndex(
            model_name="loanscheduleline",
            index=models.Index(
                condition=models.Q(("posted_journal__isnull", False)),
                fields=["organisation", "posted_journal"],
                name="finance_schedule_line_jnl_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="loanscheduleline",
            constraint=models.UniqueConstraint(
                fields=("organisation", "version", "n"),
                name="finance_schedule_line_n_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="loanscheduleline",
            constraint=models.CheckConstraint(
                condition=models.Q(("n__gte", 1)),
                name="finance_schedule_line_n_positive",
            ),
        ),
        migrations.AddConstraint(
            model_name="loanscheduleline",
            constraint=models.CheckConstraint(
                condition=models.Q(("date__gte", models.F("due"))),
                name="finance_schedule_line_date_on_or_after_due",
            ),
        ),
        migrations.AddConstraint(
            model_name="loanscheduleline",
            constraint=models.CheckConstraint(
                condition=models.Q(("interest__gte", 0), ("payment__gte", 0)),
                name="finance_schedule_line_amounts_not_negative",
            ),
        ),
        migrations.AddConstraint(
            model_name="loanscheduleline",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["scheduled", "posted", "skipped"])),
                name="finance_schedule_line_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="loanscheduleline",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("posted_journal__isnull", False), ("status", "posted")),
                    models.Q(
                        models.Q(("status", "posted"), _negated=True),
                        ("posted_journal__isnull", True),
                    ),
                    _connector="OR",
                ),
                name="finance_schedule_line_journal_when_posted",
            ),
        ),
        PostgresOnly(
            sql="ALTER SEQUENCE finance_loanscheduleline_id_seq OWNED BY finance_loanscheduleline.id",
            reverse_sql=migrations.RunSQL.noop,
        ),
        EnableOrgRLS("finance_loanscheduleversion"),
        EnableOrgRLS("finance_loanscheduleline"),
        PostgresOnly(sql=POSTED_IMMUTABLE, reverse_sql=POSTED_IMMUTABLE_REVERSE),
    ]
