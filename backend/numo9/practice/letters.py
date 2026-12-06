"""Engagement letter templates (O-02-T04): versions, the default text and rendering.

- ``current_template(practice)`` — the practice's newest template version; the first call creates
  version 1 from Numo9's default letter (original wording, English and French — client review
  pending like other placeholder copy, Phase 4 §1.4 item 7);
- ``save_template(practice, name, body_en, body_fr)`` — a new version (letters keep theirs);
- ``render_text(body, values)`` — fills ``{placeholder}`` fields; unknown fields are refused when a
  template is saved (``practice.letter.unknown_field``) and left as typed when rendering;
- ``letter_values(engagement, language)`` — the fields of one engagement: organisation, practice,
  services (one line each with quantity and price), period, fees (total, "plus applicable taxes"),
  engagement date, owner, number.

Issuing (O-02-T06): ``issue_letter(engagement, user=…)`` renders the current template for the
engagement in the organisation's language, makes the PDF (``practice/engagement_letter.html`` on
the A-10 WeasyPrint pipeline, Letter 8.5 × 11 in, 1 in margins), stores it with the client
organisation's documents (A-06) tagged with the engagement number and records an
``EngagementLetter`` (next version, SHA-256 of the exact bytes stored). ``preview_text`` is the
same text without issuing anything, so the preview equals the file.

Fields: ``{organisation}``, ``{practice}``, ``{number}``, ``{services}``, ``{period}``,
``{fees}``, ``{date}``, ``{owner}``.
"""

from __future__ import annotations

import re
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import translation
from django.utils.translation import gettext as _

from numo9.tenancy.models import Practice

from .models import Engagement, EngagementLetterTemplate, EngagementLine

FIELDS = ("organisation", "practice", "number", "services", "period", "fees", "date", "owner")
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")

DEFAULT_NAME_EN = "Engagement letter"


def _default_body() -> str:
    """Numo9's default letter (original wording), in the active language: one gettext message per
    paragraph, joined by blank lines."""
    paragraphs = [
        "{date}",
        "{organisation}",
        _("Engagement letter {number}"),
        _(
            "This letter confirms the services {practice} will provide to {organisation} and the "
            "terms we agreed on."
        ),
        _("Services:") + "\n{services}",
        _("Period covered: {period}"),
        _("Fees: {fees}, invoiced as the services are completed."),
        _(
            "Your responsibilities: you keep complete and accurate records and give us the "
            "documents and information we request by their due dates. Our work relies on what "
            "you provide; we don't audit it unless an audit is one of the services above."
        ),
        _(
            "Our responsibilities: we do the work with professional care, keep your information "
            "confidential and tell you promptly about anything that needs your decision."
        ),
        _(
            "This letter stays in force for the period above and for later periods of recurring "
            "services until either of us ends it in writing."
        ),
        "{owner}\n{practice}",
    ]
    return "\n\n".join(paragraphs)


def check_fields(body: str) -> None:
    unknown = sorted({name for name in PLACEHOLDER.findall(body) if name not in FIELDS})
    if unknown:
        raise ValidationError(
            _("Unknown fields: %(fields)s. Use %(known)s.")
            % {
                "fields": ", ".join(f"{{{u}}}" for u in unknown),
                "known": ", ".join(f"{{{f}}}" for f in FIELDS),
            },
            code="practice.letter.unknown_field",
        )


@transaction.atomic
def save_template(
    practice: Practice, name: str, body_en: str, body_fr: str, *, user: Any = None
) -> EngagementLetterTemplate:
    for body in (body_en, body_fr):
        check_fields(body)
    latest = EngagementLetterTemplate.objects.for_practice(practice).order_by("-version").first()
    row = EngagementLetterTemplate(
        practice=practice,
        name=" ".join(name.split())[:120] or DEFAULT_NAME_EN,
        version=(latest.version + 1) if latest else 1,
        body_en=body_en,
        body_fr=body_fr,
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    row.save()
    return row


def current_template(practice: Practice) -> EngagementLetterTemplate:
    found: EngagementLetterTemplate | None = (
        EngagementLetterTemplate.objects.for_practice(practice).order_by("-version").first()
    )
    if found is not None:
        return found
    with translation.override("en-ca"):
        body_en = _default_body()
        name = _("Engagement letter")
    with translation.override("fr-ca"):
        body_fr = _default_body()
    return save_template(practice, name, body_en, body_fr)


def render_text(body: str, values: dict[str, str]) -> str:
    return PLACEHOLDER.sub(lambda m: values.get(m.group(1), m.group(0)), body)


def _money(amount: Any, language: str) -> str:
    text = f"{amount:,.2f}"
    if language.startswith("fr"):
        return text.replace(",", " ").replace(".", ",") + " $"
    return f"${text}"


def letter_values(engagement: Engagement, language: str) -> dict[str, str]:
    from .engagements import total

    lines = EngagementLine.objects.for_practice(engagement.practice_id).filter(
        engagement=engagement
    )
    with translation.override(language):
        services = "\n".join(
            f"- {line.description} — {line.quantity.normalize():f} × "
            f"{_money(line.unit_price, language)}"
            for line in lines
        )
        if engagement.period_start and engagement.period_end:
            period = f"{engagement.period_start.isoformat()} – {engagement.period_end.isoformat()}"
        elif engagement.period_start:
            period = _("from %(date)s") % {"date": engagement.period_start.isoformat()}
        else:
            period = _("as agreed")
        fees = _("%(amount)s plus applicable taxes") % {
            "amount": _money(total(engagement), language)
        }
        owner = engagement.owner_staff.user.name if engagement.owner_staff else ""
    return {
        "organisation": engagement.organisation.name,
        "practice": engagement.practice.name,
        "number": engagement.number,
        "services": services,
        "period": period,
        "fees": fees,
        "date": engagement.engagement_date.isoformat(),
        "owner": owner,
    }


def render_letter_text(
    engagement: Engagement, template: EngagementLetterTemplate, language: str
) -> str:
    body = template.body_fr if language.startswith("fr") else template.body_en
    return render_text(body, letter_values(engagement, language))


def letter_language(engagement: Engagement) -> str:
    return "fr-ca" if str(engagement.organisation.locale).lower().startswith("fr") else "en-ca"


def preview_text(engagement: Engagement, language: str | None = None) -> str:
    """What the next letter of ``engagement`` will say (the editor's preview)."""
    return render_letter_text(
        engagement, current_template(engagement.practice), language or letter_language(engagement)
    )


def letter_pdf(engagement: Engagement, text: str, version: int, language: str) -> bytes:
    from numo9.documents.pdf import render_pdf

    return render_pdf(
        "practice/engagement_letter.html",
        {
            "title": engagement.number,
            "practice": engagement.practice.name,
            "number": engagement.number,
            "version": version,
            "text": text,
        },
        locale=language,
    )


@transaction.atomic
def issue_letter(engagement: Engagement, *, user: Any = None, language: str | None = None) -> Any:
    """A new letter version for ``engagement``: text, PDF stored with the client's documents,
    SHA-256 — status ``sent``; a previous letter still waiting for its signature is withdrawn."""
    from django.utils import timezone

    from .esign import _store, sha256
    from .models import EngagementLetter

    Engagement._base_manager.select_for_update().get(pk=engagement.pk)
    language = language or letter_language(engagement)
    template = current_template(engagement.practice)
    text = render_letter_text(engagement, template, language)
    latest = (
        EngagementLetter._base_manager.filter(engagement=engagement).order_by("-version").first()
    )
    version = (latest.version + 1) if latest else 1
    # Re-issuing withdraws the letter still waiting for its signature (a signed one stays).
    for pending in EngagementLetter._base_manager.filter(engagement=engagement, status="sent"):
        pending.status = "withdrawn"
        pending.withdrawn_at = timezone.now()
        pending.save(update_fields=["status", "withdrawn_at", "updated_at"])
    pdf = letter_pdf(engagement, text, version, language)
    letter = EngagementLetter(
        practice_id=engagement.practice_id,
        engagement=engagement,
        version=version,
        template=template,
        language=language,
        text=text,
        sha256=sha256(pdf),
        sent_at=timezone.now(),
        created_by=user if getattr(user, "is_authenticated", False) else None,
    )
    letter.document = _store(letter, f"{engagement.number}-letter-v{version}.pdf", pdf)
    letter.save()
    return letter
