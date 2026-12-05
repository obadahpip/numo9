from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The record types of the people (HR) audit history (M-01).
PEOPLE_AUDIT_TYPES = ("people.Worker",)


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

        # The workers' history in the audit viewer: ``?scope=people``.
        register_scope("people", PEOPLE_AUDIT_TYPES)
        SWEEP_FACTORIES["people.Worker"] = _sweep_worker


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
