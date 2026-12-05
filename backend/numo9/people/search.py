"""Workers in the global search (M-01-T17, A-09).

A worker is found by name — legal first and last name and preferred name (words) — and, exactly,
by **employee number** (``Doc.code``: typing "E-0007" puts the worker first) or **External ID**
(``keys``). The subtitle says type, province of employment and status. The SIN is **never** part
of the document: not the number, not its last digits — searching SIN digits finds nothing (the
email is indexed for "maya@…" searches). Workers need ``payroll.hr_core.read`` (shown locked
otherwise) and ``hr.worker.view``. An archived worker leaves the index (soft delete).
"""

from __future__ import annotations

from typing import Any

from numo9.search.registry import Doc, register_provider


def worker_document(worker: Any) -> Doc | None:
    from .models import WorkerStatus, WorkerType

    org = worker.organisation.public_id
    parts = [
        str(WorkerType(worker.type).label),
        worker.province_of_employment,
        str(WorkerStatus(worker.status).label),
    ]
    names = (worker.legal_first_name, worker.legal_last_name, worker.preferred_name, worker.email)
    keys = tuple(k for k in (worker.employee_number, worker.external_id) if k)
    return Doc(
        title=worker.display_name,
        subtitle=" · ".join(p for p in parts if p),
        code=worker.employee_number,
        body=" ".join(x for x in names if x),
        date=worker.hire_date,
        url=f"/o/{org}/people/employees/{worker.public_id}",
        permission_key="hr.worker.view",
        feature_key="payroll.hr_core.read",
        keys=keys,
    )


def register() -> None:
    from .models import Worker

    register_provider(Worker, worker_document)
