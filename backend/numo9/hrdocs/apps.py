from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


def _sweep_template(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import LetterTemplate

    with org_context(organisation):
        template = LetterTemplate(
            organisation=organisation,
            name=f"Sweep letter {uuid.uuid4().hex[:8]}",
            letter_type="other",
            body="Hello.",
        )
        template.save()
        return template


def _sweep_letter(organisation: Any) -> Any:
    from numo9.people.models import Worker
    from numo9.tenancy.context import org_context

    from .models import GeneratedLetter

    template = _sweep_template(organisation)
    with org_context(organisation):
        worker = Worker(
            organisation=organisation,
            legal_first_name="Sweep",
            legal_last_name="Worker",
            province_of_employment="ON",
            hire_date=dt.date(2026, 1, 5),
        )
        worker.save()
        letter = GeneratedLetter(
            organisation=organisation,
            worker=worker,
            template=template,
            template_version=1,
            letter_type="other",
            language="en-ca",
            file_name="sweep.pdf",
        )
        letter.save()
        return letter


def _sweep_acknowledgement(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import Acknowledgement

    letter = _sweep_letter(organisation)
    with org_context(organisation):
        row = Acknowledgement(
            organisation=organisation,
            worker=letter.worker,
            document_type="hrdocs.LetterTemplate",
            document_id=letter.template.public_id,
            document_version=1,
            document_title="Sweep",
        )
        row.save()
        return row


def _sweep_policy(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .policies import create_policy

    with org_context(organisation):
        return create_policy(organisation, f"Sweep policy {uuid.uuid4().hex[:8]}", body="Text.")


def _sweep_policy_version(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    policy = _sweep_policy(organisation)
    with org_context(organisation):
        return policy.versions.get()


class HrdocsConfig(AppConfig):
    """HR documents & letters (M-05, People: HR).

    ``LetterTemplate`` (M-05-T02) — an organisation's letter templates (five built-ins seeded per
    organisation, English with French slots); merge-field registry and sandboxed rendering
    (M-05-T03); Letter PDFs (M-05-T04); generated letters attached to the worker's documents and
    optionally emailed (M-05-T05); acknowledgements of document versions (M-04-T08); the policy
    library with versions and acknowledgement requests (M-05-T07). Kept apart from
    ``numo9.people`` (the worker master)."""

    name = "numo9.hrdocs"
    label = "hrdocs"
    verbose_name = _("HR documents")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import policies  # noqa: F401  (policy publication notification event, M-05-T07)

        SWEEP_FACTORIES["hrdocs.LetterTemplate"] = _sweep_template
        SWEEP_FACTORIES["hrdocs.GeneratedLetter"] = _sweep_letter
        SWEEP_FACTORIES["hrdocs.Acknowledgement"] = _sweep_acknowledgement
        SWEEP_FACTORIES["hrdocs.Policy"] = _sweep_policy
        SWEEP_FACTORIES["hrdocs.PolicyVersion"] = _sweep_policy_version
