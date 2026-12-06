"""Permissions of People — HR (M-01-T09).

The plan splits seeing a worker from seeing their SIN or bank details (gap 40):

- ``hr.worker.view`` / ``hr.worker.edit`` — the worker master (list, profile, add, change status,
  import). Module ``hr``: the HR role and the practice payroll specialist get both; the Payroll
  role gets ``view`` (it pays the workers); owners / admins / accountant delegates get both.
- ``payroll.sin.view`` / ``payroll.bank.view`` — reveal the full SIN / bank account number. Module
  ``payroll``, high risk: the Payroll role and the payroll specialist get them, the **HR role does
  not**; every reveal also needs a password (or authenticator) confirmation in the last 5 minutes
  (``numo9.people.reveal_api``) and is audited.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

WORKER_VIEW = register(
    Permission(
        "hr.worker.view",
        _("See employees and contractors (SIN and bank numbers stay masked)"),
        "hr",
        Risk.MEDIUM,
    )
)

WORKER_EDIT = register(
    Permission(
        "hr.worker.edit",
        _("Add, change, import and archive employees and contractors"),
        "hr",
        Risk.HIGH,
    )
)

SIN_VIEW = register(
    Permission(
        "payroll.sin.view",
        _("Reveal a worker's full SIN (password confirmed, logged)"),
        "payroll",
        Risk.HIGH,
    )
)

BANK_VIEW = register(
    Permission(
        "payroll.bank.view",
        _("Reveal a worker's full bank account number (password confirmed, logged)"),
        "payroll",
        Risk.HIGH,
    )
)

# ---- Worker classification (N-11-T08) -----------------------------------------------------------
# Module ``payroll``: a determination sets the source-deduction treatment (CPP / EI / income tax
# withheld or not, T4 vs T4A). The Payroll role and the practice payroll specialist get all three;
# owners / admins too; the HR role none (it isn't a payroll decision of HR's).

CLASSIFICATION_VIEW = register(
    Permission(
        "payroll.classification.view",
        _("See worker-classification assessments, suggestions and determinations"),
        "payroll",
        Risk.LOW,
    )
)

CLASSIFICATION_EDIT = register(
    Permission(
        "payroll.classification.edit",
        _("Start and answer worker-classification assessments and attach evidence"),
        "payroll",
        Risk.MEDIUM,
    )
)

CLASSIFICATION_DETERMINE = register(
    Permission(
        "payroll.classification.determine",
        _("Record a worker's classification (employee or contractor treatment, audited)"),
        "payroll",
        Risk.HIGH,
    )
)
