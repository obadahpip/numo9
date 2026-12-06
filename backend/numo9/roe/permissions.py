"""Permissions of Records of Employment (N-09-T08), module ``payroll``.

- ``payroll.roe.view`` — see ROEs, their blocks (SIN masked), validation and the printable
  summary;
- ``payroll.roe.manage`` — prepare ROEs: create, edit the blocks, mark ready, record the
  submission (serial number) and start an amended ROE;
- ``payroll.roe.generate`` — create and download the ROE Web XML file, which holds the
  employee's full SIN (not a read-only action: read-only roles don't get it).
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

ROE_VIEW = register(
    Permission(
        "payroll.roe.view",
        _("See Records of Employment: blocks, validation and the printable summary"),
        "payroll",
        Risk.MEDIUM,
    )
)

ROE_MANAGE = register(
    Permission(
        "payroll.roe.manage",
        _(
            "Prepare Records of Employment: edit the blocks, mark ready, record the ROE Web "
            "serial number, amend"
        ),
        "payroll",
        Risk.MEDIUM,
    )
)

ROE_EXPORT = register(
    Permission(
        "payroll.roe.generate",
        _("Download the ROE Web file of Records of Employment (holds full SINs)"),
        "payroll",
        Risk.HIGH,
    )
)
