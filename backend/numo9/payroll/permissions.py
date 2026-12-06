"""Permissions of the Payroll module (Component N). N-01-T06: see the constants in use; N-02-T18:
see, approve and post pay runs (approving also needs a pay-run approval limit, A-03); N-02-T13:
prepare pay runs and manage pay schedules; N-03-T12: pay item types, employer rates and
employees' pay items; N-12-T13: the platform console's CRA tables (upload,
validate, activate editions)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, Scope, register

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

# ---- pay schedules and run preparation (N-02-T13) --------------------------------------------

RUNS_PREPARE = register(
    Permission(
        "payroll.runs.prepare",
        _(
            "Prepare pay runs: create them, change hours and earnings, calculate, submit for "
            "approval and discard drafts"
        ),
        "payroll",
        Risk.HIGH,
    )
)

SCHEDULES_MANAGE = register(
    Permission(
        "payroll.schedules.manage",
        _("Add, change and archive pay schedules (frequency, period dates, pay date rules)"),
        "payroll",
        Risk.MEDIUM,
    )
)


# ---- earnings, deductions and benefits (N-03-T12) ------------------------------------------

ITEMS_VIEW = register(
    Permission(
        "payroll.items.view",
        _(
            "See pay item types, the T4 / RL-1 boxes they report in, employer contribution rates "
            "and employees' pay items and benefits"
        ),
        "payroll",
        Risk.MEDIUM,
    )
)

ITEMS_MANAGE = register(
    Permission(
        "payroll.items.manage",
        _(
            "Create and change pay item types (treatment, calculation, slip boxes) and employer "
            "contribution rates"
        ),
        "payroll",
        Risk.HIGH,
    )
)

PAY_ITEMS_MANAGE = register(
    Permission(
        "payroll.pay_items.manage",
        _("Add, change and end employees' pay items and taxable benefits"),
        "payroll",
        Risk.HIGH,
    )
)


# ---- CRA tables, platform console (N-12-T13) -------------------------------------------------

EDITIONS_MANAGE = register(
    Permission(
        "platform.payroll_editions.manage",
        _(
            "Upload, validate and activate the CRA payroll tables (editions) every organisation's "
            "payroll uses"
        ),
        "platform",
        Risk.CRITICAL,
        Scope.PLATFORM,
    )
)
