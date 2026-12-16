from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The record types of the people (HR) audit history (M-01).
PEOPLE_AUDIT_TYPES = (
    "people.Worker",
    "people.Department",
    "people.Position",
    "people.WorkerAssignment",
    "people.TD1Claim",
    "people.WorkerUser",
    "people.SelfServiceSettings",
    "people.ProfileChangeRequest",
)


class PeopleConfig(AppConfig):
    """People — HR (Phase 3, Component M): the worker master (M-01) — employees and contractors
    with their SIN and bank details encrypted (S-03 ``EncryptedField``), effective-dated province
    of employment, employment periods and status lifecycle. M-02 adds departments, positions and
    assignments; payroll (N-*) reads workers from here."""

    name = "numo9.people"
    label = "people"
    verbose_name = _("People")

    def ready(self) -> None:
        from numo9.audit.query import register_scope
        from numo9.tenancy.sweep import SWEEP_FACTORIES
        from numo9.workspace.saved_views import register_list

        # Saved views of the worker list (M-01-T11).
        register_list("people.workers", _("Workers"))

        from numo9.imports.fields import register_entity
        from numo9.imports.runs import register_runner

        from .importing import WORKER_IMPORT, import_workers

        # Worker import (M-01-T15) on the B-03 framework (stored runs, template).
        register_entity(WORKER_IMPORT)
        register_runner(WORKER_IMPORT.key, import_workers)

        from .search import register as register_search

        # Workers in the global search: name, employee number, External ID — never SIN (T17).
        register_search()

        from .checklists import connect as connect_checklists

        # Hire / termination → onboarding / offboarding checklist job (M-04-T03).
        connect_checklists()

        from numo9.tenancy.signals import invitation_accepted

        from .worker_users import on_invitation_accepted

        # Accepting a self-service invitation links the worker it was sent for (M-06-T11).
        invitation_accepted.connect(on_invitation_accepted, dispatch_uid="people.self_service")

        from django.db.models.signals import post_save

        from numo9.purchases.models import Bill

        from .self_service_notices import on_bill_saved

        # Y-03-T23: self-service notifications (events registered on import); a paid
        # reimbursement bill tells the claimant.
        post_save.connect(on_bill_saved, sender=Bill, dispatch_uid="people.claim_reimbursed")

        # The workers' history in the audit viewer: ``?scope=people``.
        register_scope("people", PEOPLE_AUDIT_TYPES)
        SWEEP_FACTORIES["people.Worker"] = _sweep_worker
        SWEEP_FACTORIES["people.Department"] = _sweep_department
        SWEEP_FACTORIES["people.Position"] = _sweep_position
        SWEEP_FACTORIES["people.WorkerAssignment"] = _sweep_assignment
        SWEEP_FACTORIES["people.ClassificationAssessment"] = _sweep_assessment  # N-11-T08
        # M-04-T10: checklists, TD1 forms, direct-deposit submissions.
        SWEEP_FACTORIES["people.WorkerChecklist"] = _sweep_checklist
        SWEEP_FACTORIES["people.TD1Claim"] = _sweep_td1
        SWEEP_FACTORIES["people.DirectDepositSubmission"] = _sweep_deposit
        SWEEP_FACTORIES["people.WorkerUser"] = _sweep_worker_user
        SWEEP_FACTORIES["people.ProfileChangeRequest"] = _sweep_change_request


def _sweep_worker(organisation: Any) -> Any:
    import datetime as dt
    import uuid

    from numo9.tenancy.context import org_context

    from .models import Worker

    with org_context(organisation):
        return Worker.objects.create(
            organisation=organisation,
            legal_first_name="Sweep",
            legal_last_name=uuid.uuid4().hex[:8],
            email="sweep@example.ca",
            province_of_employment="ON",
            hire_date=dt.date(2026, 1, 5),
        )


def _sweep_department(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import Department

    with org_context(organisation):
        return Department.objects.create(
            organisation=organisation, code=f"D{uuid.uuid4().hex[:6]}", name="Sweep"
        )


def _sweep_position(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import Position

    with org_context(organisation):
        return Position.objects.create(
            organisation=organisation, title="Sweep", department=_sweep_department(organisation)
        )


def _sweep_assignment(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import WorkerAssignment

    with org_context(organisation):
        return WorkerAssignment.objects.create(
            organisation=organisation,
            worker=_sweep_worker(organisation),
            position=_sweep_position(organisation),
            effective_from=dt.date(2026, 1, 5),
        )


def _sweep_assessment(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .classification_models import ClassificationAssessment, current_set

    with org_context(organisation):
        return ClassificationAssessment.objects.create(
            organisation=organisation, worker=_sweep_worker(organisation), factor_set=current_set()
        )


def _sweep_checklist(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .checklist_models import WorkerChecklist
    from .checklists import default_template, ensure_default_templates

    with org_context(organisation):
        ensure_default_templates(organisation)
        return WorkerChecklist.objects.create(
            organisation=organisation,
            worker=_sweep_worker(organisation),
            template=default_template(organisation, "onboarding"),
            kind="onboarding",
            name="Sweep",
            anchor_date=dt.date(2026, 1, 5),
        )


def _sweep_td1(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .td1_models import TD1Claim

    with org_context(organisation):
        row = TD1Claim(
            organisation=organisation,
            worker=_sweep_worker(organisation),
            jurisdiction="FED",
            tax_year=2026,
            total_claim_amount=0,
        )
        row.save()
        return row


def _sweep_deposit(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import DirectDepositSubmission

    with org_context(organisation):
        return DirectDepositSubmission.objects.create(
            organisation=organisation, worker=_sweep_worker(organisation), source="hr"
        )


def _sweep_worker_user(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .selfservice_models import WorkerUser

    with org_context(organisation):
        return WorkerUser.objects.create(
            organisation=organisation, worker=_sweep_worker(organisation), email="sweep@example.ca"
        )


def _sweep_change_request(organisation: Any) -> Any:
    import datetime as dt
    import uuid

    from django.contrib.auth import get_user_model

    from numo9.tenancy.context import org_context

    from .selfservice_models import ProfileChangeRequest

    user = get_user_model().objects.create_user(
        f"sweep-{uuid.uuid4().hex[:8]}@example.invalid", name="Sweep"
    )
    with org_context(organisation):
        return ProfileChangeRequest.objects.create(
            organisation=organisation,
            worker=_sweep_worker(organisation),
            kind="td1",
            payload={"jurisdiction": "FED", "tax_year": 2026, "total_claim_amount": "1.00"},
            effective_from=dt.date(2026, 1, 1),
            requested_by=user,
        )
