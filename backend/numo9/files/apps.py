from typing import Any

from django.apps import AppConfig


class FilesConfig(AppConfig):
    """File storage and the documents inbox (A-06): documents, attachments, storage, scanning,
    previews, inbound email."""

    name = "numo9.files"
    label = "files"
    verbose_name = "Files and documents"

    def ready(self) -> None:
        # Tenant sweep (A-01-T09, A-06-T14): a clean document of the organisation for every
        # documents endpoint (the generic factory can't fill the period and key formats).
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["files.Document"] = _sweep_document
        SWEEP_FACTORIES["files.InboundAddress"] = _sweep_inbound_address
        SWEEP_FACTORIES["files.Attachment"] = _sweep_attachment
        SWEEP_FACTORIES["files.UploadSession"] = _sweep_upload_session  # Y-02-T32


def _sweep_document(organisation: Any) -> Any:
    from .models import Document, DocumentStatus
    from .storage import new_key

    document = Document(
        organisation=organisation,
        name="sweep.pdf",
        file_key=new_key(organisation, "sweep.pdf"),
        mime="application/pdf",
        size=10,
        status=DocumentStatus.CLEAN,
    )
    document.save()
    return document


def _sweep_inbound_address(organisation: Any) -> Any:
    from .inbound import inbound_address

    return inbound_address(organisation)


def _sweep_attachment(organisation: Any) -> Any:
    from django.contrib.contenttypes.models import ContentType

    from .models import Attachment, Document

    document = _sweep_document(organisation)
    link = Attachment(
        organisation=organisation,
        document=document,
        content_type=ContentType.objects.get_for_model(Document),
        object_public_id=document.public_id,
    )
    link.save()
    return link


def _sweep_upload_session(organisation: Any) -> Any:
    """An open upload session of the organisation, started by one of its members (the sweep's
    signed-in owner in Org 2), so the session endpoints are reachable for their own person."""
    import datetime as dt

    from django.contrib.auth import get_user_model
    from django.utils import timezone

    from numo9.tenancy.models import OrganisationMember

    from .upload_session_models import UploadSession

    member = OrganisationMember.objects.filter(organisation=organisation).first()
    user = (
        member.user
        if member is not None
        else get_user_model().objects.create_user(
            f"sweep-upload-{organisation.public_id}@example.invalid", name="Sweep"
        )
    )
    document = _sweep_document(organisation)
    session = UploadSession(
        organisation=organisation,
        document=document,
        idempotency_key=f"sweep-{document.public_id}",
        filename="sweep.pdf",
        content_type="application/pdf",
        size=10,
        sha256="0" * 64,
        upload_id="sweep",
        part_size=5 * 1024 * 1024,
        part_count=1,
        expires_at=timezone.now() + dt.timedelta(hours=1),
        uploaded_by=user,
    )
    session.save()
    return session
