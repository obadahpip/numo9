"""Permissions of year-end slips (N-08), module ``payroll``.

- ``payroll.yearend.view`` — see the year-end hub, slips, Summaries, the T5 worksheet and the
  transmitter settings (never a full SIN or BN);
- ``payroll.yearend.manage`` — change the transmitter settings and the T5 worksheet (flagged
  accounts, recipients, payments), and prepare slips.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

YEAREND_VIEW = register(
    Permission(
        "payroll.yearend.view",
        _(
            "See year-end slips (T4, T4A, T5), their Summaries, the T5 worksheet and the "
            "transmitter"
        ),
        "payroll",
        Risk.MEDIUM,
    )
)

YEAREND_MANAGE = register(
    Permission(
        "payroll.yearend.manage",
        _("Prepare year-end slips: transmitter settings, T4A box mapping and the T5 worksheet"),
        "payroll",
        Risk.HIGH,
    )
)
