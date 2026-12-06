"""Employee self-service (M-06-T02): the worker ↔ user link (one live link per worker and per
user in an organisation) and the organisation's self-service settings, forced RLS.

The backfill keeps what the stop-gap email matching did before this link existed (leave routing,
the timesheet import, policy notifications): a live worker whose email is the sign-in email of
exactly one active member of its organisation — and the only live worker with that email — is
linked to that member. Ambiguous cases are left for HR to link or invite.
"""

import uuid
from typing import Any

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.context import org_context
from numo9.tenancy.rls import EnableOrgRLS


def backfill_links(apps: Any, schema_editor: Any) -> None:
    from django.utils import timezone

    Organisation = apps.get_model("tenancy", "Organisation")  # noqa: N806
    OrganisationMember = apps.get_model("tenancy", "OrganisationMember")  # noqa: N806
    Worker = apps.get_model("people", "Worker")  # noqa: N806
    WorkerUser = apps.get_model("people", "WorkerUser")  # noqa: N806
    for organisation in Organisation.objects.all():
        with org_context(organisation):
            workers = list(
                Worker.objects.filter(organisation=organisation, deleted_at__isnull=True)
                .exclude(email="")
                .only("id", "email")
            )
            if not workers:
                continue
            by_email: dict[str, list[Any]] = {}
            for worker in workers:
                by_email.setdefault(worker.email.strip().lower(), []).append(worker)
            members: dict[str, list[int]] = {}
            for user_id, email in OrganisationMember.objects.filter(
                organisation=organisation, user__is_active=True
            ).values_list("user_id", "user__email"):
                members.setdefault(email.strip().lower(), []).append(user_id)
            now = timezone.now()
            for email, found in by_email.items():
                users = members.get(email, [])
                if len(found) != 1 or len(users) != 1:
                    continue
                WorkerUser.objects.create(
                    organisation=organisation, worker=found[0], user_id=users[0], linked_at=now
                )


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0017_td1_claim"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SelfServiceSettings",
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
                    "terminated_access_days",
                    models.PositiveSmallIntegerField(
                        default=90,
                        verbose_name="days terminated employees keep their pay stubs and slips",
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
            ],
            options={
                "verbose_name": "self-service settings",
                "verbose_name_plural": "self-service settings",
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("organisation",),
                        name="people_selfservicesettings_one_per_org",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="WorkerUser",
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
                    "email",
                    models.EmailField(blank=True, max_length=254, verbose_name="invited email"),
                ),
                (
                    "linked_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="linked at"),
                ),
                (
                    "tour_completed_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="tour completed at"),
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
                    "invitation",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="tenancy.invitation",
                        verbose_name="invitation",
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
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="worker_links",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="user",
                    ),
                ),
                (
                    "worker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="user_links",
                        to="people.worker",
                        verbose_name="worker",
                    ),
                ),
            ],
            options={
                "verbose_name": "self-service link",
                "verbose_name_plural": "self-service links",
                "ordering": ("organisation", "id"),
                "constraints": [
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True)),
                        fields=("worker",),
                        name="people_workeruser_one_per_worker",
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("deleted_at__isnull", True), ("user__isnull", False)),
                        fields=("organisation", "user"),
                        name="people_workeruser_one_per_user",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("user__isnull", False),
                            models.Q(("email", ""), _negated=True),
                            _connector="OR",
                        ),
                        name="people_workeruser_user_or_email",
                    ),
                ],
            },
        ),
        EnableOrgRLS("people_selfservicesettings"),
        EnableOrgRLS("people_workeruser"),
        migrations.RunPython(backfill_links, migrations.RunPython.noop),
    ]
