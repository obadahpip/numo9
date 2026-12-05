"""Permissions of the Payroll module (Component N). N-01-T06: see the constants in use; N-02-T18:
see, approve and post pay runs (approving also needs a pay-run approval limit, A-03)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

CONSTANTS_VIEW = register(
    Permission(
        "payroll.constants.view",
        _(
            "See the payroll tables in use: the CRA edition, CPP, EI, QPP, QPIP and income tax "
            "figures for a pay date and province"
        ),
        "payroll",
        Risk.LOW,
    )
)

# ---- pay runs (N-02-T18) ---------------------------------------------------------------------

RUNS_VIEW = register(
    Permission(
        "payroll.runs.view",
        _("See pay runs: totals, approval history and the payroll journal (never SIN or bank)"),
        "payroll",
        Risk.MEDIUM,
    )
)

RUNS_APPROVE = register(
    Permission(
        "payroll.runs.approve",
        _("Approve pay runs within your pay-run approval limit (never your own)"),
        "payroll",
        Risk.HIGH,
    )
)

RUNS_POST = register(
    Permission(
        "payroll.runs.post",
        _("Post approved pay runs to the ledger as payroll journals"),
        "payroll",
        Risk.HIGH,
    )
)
