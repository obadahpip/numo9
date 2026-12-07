from __future__ import annotations

from typing import TYPE_CHECKING

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

if TYPE_CHECKING:
    from numo9.tenancy.models import Organisation, OrgOwnedModel


class DocumentsConfig(AppConfig):
    name = "numo9.documents"
    label = "documents"
    verbose_name = _("Documents")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["documents.IssuedDocument"] = _sweep_issued  # X-02-T24 routes


def _sweep_issued(organisation: Organisation) -> OrgOwnedModel:
    """An issued-document language row for the tenant sweep (its document need not exist)."""
    import uuid

    from .models import IssuedDocument

    return IssuedDocument._base_manager.create(
        organisation=organisation,
        kind="invoice",
        document_id=uuid.uuid4(),
        language="en-ca",
        source="default",
    )
