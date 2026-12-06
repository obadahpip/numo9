"""Permissions of HR documents & letters (M-05-T05).

- ``hr.documents.view`` — see letter templates, the merge fields and the letters generated for
  workers (read-only: the Payroll role, which sees HR read-only, gets it);
- ``hr.documents.edit`` — create, change, restore and archive letter templates;
- ``hr.documents.generate`` — check and generate a letter for a worker (PDF saved to the worker's
  documents, optionally emailed). Module ``hr``: the HR role, the practice payroll specialist,
  owners and admins get them.
"""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

DOCUMENTS_VIEW = register(
    Permission(
        "hr.documents.view",
        _("See HR letter templates and the letters generated for employees"),
        "hr",
        Risk.MEDIUM,
    )
)

DOCUMENTS_EDIT = register(
    Permission(
        "hr.documents.edit",
        _("Create and change HR letter templates"),
        "hr",
        Risk.MEDIUM,
    )
)

DOCUMENTS_GENERATE = register(
    Permission(
        "hr.documents.generate",
        _("Generate HR letters for employees and email them"),
        "hr",
        Risk.HIGH,
    )
)
