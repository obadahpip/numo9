"""Generate a letter for a worker (M-05-T05).

``generate_letter(worker, template, inputs=…, email=…, user=…)``, in the caller's transaction:

1. the merge context (the worker, the values typed in — ``merge.INPUT_KEYS`` only — the user as
   default signatory) in the template's language;
2. the Letter PDF (``pdf.render_letter_pdf``);
3. the PDF stored in the organisation's documents (``files.services.store_received`` — checked
   and virus-scanned like any file, A-06) and **attached to the worker**
   (``files.attachments.attach(document, "people.Worker", …)``): it appears in the worker's
   Documents (``GET /files/attachments?record_type=people.Worker&record_id=…``);
4. a ``GeneratedLetter`` row (template version, language, subject, values typed in — audited);
5. optionally an email to the worker's address with the PDF attached (A-07 ``queue_email``, sent
   when the transaction commits, from the organisation's verified domain; ``email/hr_letter``
   template in the letter's language). A worker without an email address is refused
   (``hrdocs.letter.no_email``) before anything is made.

The letter is in the employee's language (gap 42) unless another is asked for: ``variant_for``
picks the template's written variant in that language (same key), else the English text with
``fallback`` set (M-05-T11 — an unwritten French slot).

``check_letter`` (M-05-T06) lists the merge fields the template uses that have no value (each
with its label, group and where to fix it) before anything is generated; ``generate_letter``
runs the same check and refuses with ``LetterMissingFields`` (``hrdocs.letter.missing_fields``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from .merge import INPUT_KEYS, MergeContext, MissingField, missing_fields, tags_in
from .models import GeneratedLetter, HrDocsError, LetterTemplate
from .pdf import render_letter_pdf

WORKER_RECORD = "people.Worker"
EMAIL_KIND = "hrdocs.letter"


class LetterMissingFields(HrDocsError):
    """Generation refused: merge fields without a value (``missing``, M-05-T06)."""

    code = "hrdocs.letter.missing_fields"

    def __init__(self, missing: list[MissingField]) -> None:
        self.missing = missing
        names = ", ".join(m.label for m in missing)
        super().__init__(
            {
                "missing": ValidationError(
                    _("Fill in the missing fields before generating: %(fields)s.")
                    % {"fields": names},
                    code=self.code,
                )
            }
        )


def variant_for(template: LetterTemplate, language: str) -> tuple[LetterTemplate, bool]:
    """The variant of ``template`` (same key) to use for a letter in ``language`` (M-05-T11,
    gap 42): the written variant in that language, else the English one — ``fallback`` is True
    when the letter can't be in the language asked for."""
    if template.language == language and template.body.strip():
        return template, False
    variants = {
        row.language: row
        for row in LetterTemplate.objects.filter(
            key=template.key, deleted_at__isnull=True, active=True
        )
    }
    wanted = variants.get(language)
    if wanted is not None and wanted.body.strip():
        return wanted, False
    for candidate in (template, variants.get("en-ca"), *variants.values()):
        if candidate is not None and candidate.body.strip():
            return candidate, candidate.language != language
    raise HrDocsError.on(
        "template",
        _("%(name)s has no text yet: write it before generating a letter.")
        % {"name": template.name},
        "hrdocs.letter.empty",
    )


@dataclass(frozen=True)
class Check:
    """What a letter would need (M-05-T06): every missing field and how many are filled."""

    missing: list[MissingField]
    filled: int
    language: str
    template: LetterTemplate
    fallback: bool = False

    @property
    def ready(self) -> bool:
        return not self.missing


def check_letter(
    worker: Any,
    template: LetterTemplate,
    *,
    inputs: dict[str, Any] | None = None,
    user: Any = None,
    language: str | None = None,
) -> Check:
    """The missing-field check, run before anything is generated, on the variant the letter
    would use (the employee's language unless ``language`` is given)."""
    template, fallback = variant_for(template, language or worker.language or "en-ca")
    context = context_for(worker, template, clean_inputs(inputs), user)
    texts = (template.subject, template.body)
    missing = missing_fields(texts, context)
    used = {key for text in texts for key in tags_in(text)}
    return Check(missing, len(used) - len(missing), template.language, template, fallback)


@dataclass(frozen=True)
class Generated:
    letter: GeneratedLetter
    attachment: Any
    email: Any = None
    fallback: bool = False


def clean_inputs(inputs: dict[str, Any] | None) -> dict[str, str]:
    """Only the typed-in keys of the registry, as stripped strings (empty ones dropped)."""
    out: dict[str, str] = {}
    for key, value in (inputs or {}).items():
        if key not in INPUT_KEYS:
            raise HrDocsError.on(
                "inputs",
                _("%(key)s can't be typed in for a letter.") % {"key": str(key)[:60]},
                "hrdocs.letter.input",
            )
        text = str(value if value is not None else "").strip()[:200]
        if text:
            out[key] = text
    return out


def context_for(
    worker: Any, template: LetterTemplate, inputs: dict[str, str], user: Any = None
) -> MergeContext:
    return MergeContext(
        template.organisation,
        worker,
        language=template.language,
        inputs=inputs,
        user=user if getattr(user, "is_authenticated", False) else None,
    )


def file_name(template: LetterTemplate, worker: Any) -> str:
    who = slugify(worker.employee_number or worker.legal_last_name) or "worker"
    return f"{template.key.replace('_', '-')}-{who}-{timezone.localdate():%Y-%m-%d}.pdf"


def generate_letter(
    worker: Any,
    template: LetterTemplate,
    *,
    inputs: dict[str, Any] | None = None,
    email: bool = False,
    user: Any = None,
    language: str | None = None,
) -> Generated:
    from numo9.files.attachments import attach
    from numo9.files.models import DocumentSource
    from numo9.files.services import store_received

    typed = clean_inputs(inputs)
    template, fallback = variant_for(template, language or worker.language or "en-ca")
    if email and not worker.email:
        raise HrDocsError.on(
            "email",
            _("%(name)s has no email address: add one on the profile or don't email the letter.")
            % {"name": worker.display_name},
            "hrdocs.letter.no_email",
        )
    context = context_for(worker, template, typed, user)
    missing = missing_fields((template.subject, template.body), context)
    if missing:
        raise LetterMissingFields(missing)
    rendered = render_letter_pdf(template, context)
    name = file_name(template, worker)
    document = store_received(
        template.organisation, name, rendered.pdf, source=DocumentSource.UPLOAD
    )
    attachment = attach(document, WORKER_RECORD, worker.public_id, user=context.user)
    letter = GeneratedLetter(
        organisation=template.organisation,
        worker=worker,
        template=template,
        template_version=template.version,
        letter_type=template.letter_type,
        language=template.language,
        subject=rendered.subject[:300],
        document=document,
        file_name=name,
        inputs=typed,
        created_by=context.user,
    )
    sent = None
    if email:
        sent = _email(letter, worker, template, rendered.subject)
        letter.emailed_to = worker.email
        letter.email_message = sent.public_id
    letter.save()
    return Generated(letter, attachment, sent, fallback)


def _email(letter: GeneratedLetter, worker: Any, template: LetterTemplate, subject: str) -> Any:
    from numo9.notifications.mail import queue_email
    from numo9.notifications.templating import render_email

    organisation = template.organisation
    email = render_email(
        "hr_letter",
        {
            "subject": subject or template.name,
            "first_name": worker.preferred_name or worker.legal_first_name,
            "letter_name": template.name,
        },
        language=template.language,
        organisation=organisation,
    )
    document = letter.document
    if document is None:  # generate_letter always stores the PDF first
        raise ValueError("A letter is emailed only after its PDF is stored.")
    return queue_email(
        worker.email,
        email.subject,
        email.text,
        html=email.html,
        organisation=organisation,
        kind=EMAIL_KIND,
        language=email.language,
        attachments=[
            {
                "key": document.file_key,
                "filename": letter.file_name,
                "content_type": "application/pdf",
            }
        ],
    )
