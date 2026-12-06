"""Permissions of Leave (M-03).

- ``hr.leave.approve`` — approve or reject any employee's leave: the HR fallback of the approval
  routing (M-03-T09) — a request goes to the employee's manager (M-02 reporting line), and to the
  people holding this permission when there is no manager (or the manager is the requester).
  Module ``hr``: the HR role, the practice payroll specialist, owners / admins get it. Nobody
  approves their own leave, whatever their permissions.

The leave APIs (M-03-T10) add the view / edit permissions they declare.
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
