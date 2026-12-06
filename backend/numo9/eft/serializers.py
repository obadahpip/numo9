"""What APIs show of stored EFT files (N-06-T08/T09): never the content, never a bank number."""

from __future__ import annotations

from typing import Any

from .models import EFTFile, EFTFileStatus


def file_summary(row: EFTFile) -> dict[str, Any]:
    originator = row.originator
    return {
        "id": str(row.public_id),
        "file_name": row.file_name,
        "file_creation_number": row.file_creation_number,
        "creation_date": row.creation_date.isoformat(),
        "due_date": row.due_date.isoformat(),
        "payment_count": row.payment_count,
        "total": f"{row.total:.2f}",
        "sha256": row.sha256,
        "status": row.status,
        "status_label": str(EFTFileStatus(row.status).label),
        "originator": {"id": str(originator.public_id), "name": originator.name},
        "excluded": row.excluded,
        "created_at": row.created_at.isoformat(),
        "created_by": (
            str(getattr(row.created_by, "name", "") or getattr(row.created_by, "email", ""))
            if row.created_by_id
            else None
        ),
        "download_count": row.download_count,
        "last_downloaded_at": (
            row.last_downloaded_at.isoformat() if row.last_downloaded_at else None
        ),
    }
