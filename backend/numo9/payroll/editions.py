"""Edition services: upload with the duplicate guard (N-12-T06), validation, the document of a
stored edition.

``upload_edition(data, filename, uploaded_by)``:

1. the file's SHA-256 (``checksum_of``) is looked up first — the same file uploaded twice is
   refused with ``payroll.edition.duplicate`` naming the edition it already is (the unique
   database constraint closes the race between two simultaneous uploads);
2. the file is parsed (N-12-T04); a file with parse errors creates nothing and returns the
   errors;
3. otherwise a **draft** edition is created with its figures (the child tables, N-12-T03), the
   parsed payload and the metadata, and validated at once (``validate_edition``): clean → it
   moves to **validated**; problems → it stays a draft with its ``validation_report``.

``edition_document(edition)`` rebuilds the ``EditionDocument`` from the stored tables (the
figures every calculation reads), for validation, the diff (N-12-T07) and the constants (N-01).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .models import (
    ClaimCode,
    EditionStatus,
    FederalBracket,
    MiscConstant,
    PayrollEdition,
    PayrollError,
    ProvincialBracket,
    ProvincialConstant,
    SourceFormat,
    StatutoryConstant,
)
from .parser import (
    BracketRow,
    ClaimCodeRow,
    EditionDocument,
    Metadata,
    MiscRow,
    ProvincialBracketRow,
    ProvincialConstantRow,
    RowError,
    StatutoryRow,
    parse_edition,
)
from .validators import validate_document


@dataclass
class UploadResult:
    edition: PayrollEdition | None
    errors: list[RowError] = field(default_factory=list)

    @property
    def report(self) -> list[dict[str, Any]]:
        return [e.as_dict() for e in self.errors]


def checksum_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _duplicate_error(existing: PayrollEdition) -> PayrollError:
    return PayrollError.on(
        "file",
        _("This file was already uploaded as %(edition)s (%(status)s).")
        % {"edition": existing.name, "status": EditionStatus(existing.status).label},
        "payroll.edition.duplicate",
    )


def upload_edition(data: bytes, filename: str, uploaded_by: Any = None) -> UploadResult:
    checksum = checksum_of(data)
    existing = PayrollEdition._base_manager.filter(checksum=checksum).first()
    if existing is not None:
        raise _duplicate_error(existing)
    parsed = parse_edition(data, filename)
    if parsed.document is None:
        return UploadResult(None, parsed.errors)
    document = parsed.document
    meta = document.metadata
    edition = PayrollEdition(
        tax_year=meta.tax_year,
        name=meta.edition_name[:120],
        effective_from=meta.effective_from,
        source_name=filename[:255],
        source_format=parsed.format or SourceFormat.JSON,
        checksum=checksum,
        source_payload=document.to_payload(),
        metadata=meta.model_dump(mode="json"),
        uploaded_by=uploaded_by if getattr(uploaded_by, "is_authenticated", False) else None,
    )
    try:
        with transaction.atomic():
            edition.save()
            write_figures(edition, document)
            errors = validate_edition(edition, document=document)
    except IntegrityError:
        existing = PayrollEdition._base_manager.filter(checksum=checksum).first()
        if existing is None:
            raise
        raise _duplicate_error(existing) from None
    return UploadResult(edition, errors)


def write_figures(edition: PayrollEdition, document: EditionDocument) -> None:
    """Replace a draft's figures with the document's rows."""
    if not edition.is_draft:
        raise PayrollError.on(
            "edition",
            _("Only a draft edition's figures can be written."),
            "payroll.edition.figures_frozen",
        )
    for model in (
        FederalBracket,
        ProvincialBracket,
        ProvincialConstant,
        StatutoryConstant,
        MiscConstant,
        ClaimCode,
    ):
        model.objects.filter(edition=edition).delete()
    FederalBracket.objects.bulk_create(
        FederalBracket(edition=edition, **r.model_dump()) for r in document.federal
    )
    ProvincialBracket.objects.bulk_create(
        ProvincialBracket(edition=edition, **r.model_dump()) for r in document.provinces
    )
    ProvincialConstant.objects.bulk_create(
        ProvincialConstant(edition=edition, **r.model_dump()) for r in document.provincial_constants
    )
    StatutoryConstant.objects.bulk_create(
        StatutoryConstant(edition=edition, **r.model_dump()) for r in document.statutory
    )
    MiscConstant.objects.bulk_create(
        MiscConstant(edition=edition, **r.model_dump()) for r in document.misc
    )
    ClaimCode.objects.bulk_create(
        ClaimCode(edition=edition, **r.model_dump()) for r in document.claim_codes
    )


def edition_document(edition: PayrollEdition) -> EditionDocument:
    """The edition's figures as a document, read from its tables (row numbers = table order)."""
    return EditionDocument(
        metadata=Metadata.model_validate(edition.metadata),
        federal=[
            BracketRow(lower=r.lower, upper=r.upper, rate=r.rate, constant=r.constant, note=r.note)
            for r in FederalBracket.objects.filter(edition=edition).order_by("lower")
        ],
        provinces=[
            ProvincialBracketRow(
                jurisdiction=r.jurisdiction,
                lower=r.lower,
                upper=r.upper,
                rate=r.rate,
                constant=r.constant,
                note=r.note,
            )
            for r in ProvincialBracket.objects.filter(edition=edition).order_by(
                "jurisdiction", "lower"
            )
        ],
        provincial_constants=[
            ProvincialConstantRow(
                jurisdiction=r.jurisdiction, code=r.code, value=r.value, note=r.note
            )
            for r in ProvincialConstant.objects.filter(edition=edition).order_by(
                "jurisdiction", "code"
            )
        ],
        statutory=[
            StatutoryRow(plan=r.plan, code=r.code, value=r.value, note=r.note)
            for r in StatutoryConstant.objects.filter(edition=edition).order_by("plan", "code")
        ],
        misc=[
            MiscRow(code=r.code, value=r.value, note=r.note)
            for r in MiscConstant.objects.filter(edition=edition).order_by("code")
        ],
        claim_codes=[
            ClaimCodeRow(
                jurisdiction=r.jurisdiction,
                code=r.code,
                claim_from=r.claim_from,
                claim_to=r.claim_to,
                tc=r.tc,
                note=r.note,
            )
            for r in ClaimCode.objects.filter(edition=edition).order_by("jurisdiction", "code")
        ],
    )


def validate_edition(
    edition: PayrollEdition, *, document: EditionDocument | None = None
) -> list[RowError]:
    """Run the semantic checks; clean → draft moves to validated. Returns the problems."""
    if edition.status != EditionStatus.DRAFT:
        raise PayrollError.on(
            "status",
            _("Only a draft edition is validated."),
            "payroll.edition.transition",
        )
    errors = validate_document(document or edition_document(edition))
    edition.validation_report = [e.as_dict() for e in errors]
    if not errors:
        edition.transition(EditionStatus.VALIDATED)
        edition.validated_at = timezone.now()
    edition.save()
    return errors


def reopen_edition(edition: PayrollEdition) -> PayrollEdition:
    """A validated edition back to draft (to replace its figures before activation)."""
    edition.transition(EditionStatus.DRAFT)
    edition.validated_at = None
    edition.save()
    return edition
