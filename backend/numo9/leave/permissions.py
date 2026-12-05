"""Permissions of Leave (M-03).

- ``hr.leave.approve`` — approve or reject any employee's leave: the HR fallback of the approval
  routing (M-03-T09) — a request goes to the employee's manager (M-02 reporting line), and to the
  people holding this permission when there is no manager (or the manager is the requester).
  Module ``hr``: the HR role, the practice payroll specialist, owners / admins get it. Nobody
  approves their own leave, whatever their permissions.

The leave APIs (M-03-T10) add:

- ``hr.leave.view`` — see the organisation's leave policies, requests, balances, ledgers and the
  leave calendar (read-only: the Payroll role gets it — vacation flows into pay runs);
- ``hr.leave.edit`` — add and change leave policies, file / submit / cancel requests for an
  employee and adjust a balance by hand (with a reason; audited).

Deciding a request needs no further permission key: the approval inbox and the decision
endpoints are open to every member (``organisation.profile.view``) and the routing service
decides who may act — the manager the request was sent to, or ``hr.leave.approve``.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

LEAVE_APPROVE = register(
    Permission(
        "hr.leave.approve",
        _("Approve or reject any employee's leave (never their own)"),
        "hr",
        Risk.MEDIUM,
    )
)

LEAVE_VIEW = register(
    Permission(
        "hr.leave.view",
        _("See leave policies, requests, balances and the leave calendar"),
        "hr",
        Risk.LOW,
    )
)

LEAVE_EDIT = register(
    Permission(
        "hr.leave.edit",
        _("Set up leave policies, file leave for employees and adjust balances (with a reason)"),
        "hr",
        Risk.MEDIUM,
    )
)
