"""Permissions of timesheets (J-02).

- ``accounting.time.own`` — enter, time and submit **your own** time: self-service, every
  organisation role with self-service has it (like your own expense claims);
- ``accounting.time.view`` — see everyone's time and the timesheet report;
- ``accounting.time.manage`` — enter and change time for others, and set people's rates;
- ``accounting.time.approve`` — approve, reject and unapprove other people's time (A-03 roles: the
  owner, admins, the accountant delegate, practice accountants and reviewers). Nobody approves
  their own time, whatever their permissions.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

TIME_OWN = register(
    Permission(
        "accounting.time.own",
        _("Enter, time and submit your own time on projects"),
        "accounting",
        Risk.LOW,
    )
)

TIME_VIEW = register(
    Permission(
        "accounting.time.view",
        _("See everyone's time on projects"),
        "accounting",
        Risk.LOW,
    )
)

TIME_MANAGE = register(
    Permission(
        "accounting.time.manage",
        _("Enter and change time for others, and set people's rates"),
        "accounting",
        Risk.MEDIUM,
    )
)

TIME_APPROVE = register(
    Permission(
        "accounting.time.approve",
        _("Approve, reject and unapprove other people's time"),
        "accounting",
        Risk.MEDIUM,
    )
)
