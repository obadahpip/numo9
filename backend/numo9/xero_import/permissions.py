"""Permission of the Xero importer (T-01, A-03): ``data.import`` — move an organisation's books
in from exported files: upload, review the mappings, dry run, import, undo, finalise. High risk:
an import writes the whole ledger (finalising stays behind the batch's own preconditions)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.rbac.catalogue import Permission, Risk, register

DATA_IMPORT = register(
    Permission(
        "data.import",
        _(
            "Move an organisation's books in from Xero exports: upload the files, review the "
            "mappings, run the dry run and the import"
        ),
        "settings",
        Risk.HIGH,
    )
)
