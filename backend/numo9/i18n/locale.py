"""Which language a request, an email or a document uses (A-10-T14, X-01-T04, ADR-0021).

UI precedence — :class:`LocaleResolver`, first match wins:

1. the signed-in user's ``locale`` (A-02-T01) — what they chose in their profile;
2. the ``numo9_locale`` cookie — the web app's language (A-10-T13), for signed-out pages;
3. the organisation's ``default_ui_locale`` (X-01-T03) — an organisation-scoped request without
   a user's or browser's own choice (portal, pay page);
4. the browser's ``Accept-Language`` (``fr``, ``fr-FR`` → French (Canada); ``q=0`` ignored);
5. ``LANGUAGE_CODE`` (English (Canada)).

``LocaleMiddleware`` resolves steps 1, 2, 4, 5 before the tenant is known and sets
``request.locale`` / ``request.locale_source``; ``OrganisationLocaleMiddleware`` (after
``TenantContextMiddleware``) applies step 3 when the answer came only from the browser or the
default. Only the two supported locales are ever activated (whitelist).

Work without a request (emails, background jobs) uses :func:`locale_for`: the recipient user's
locale, else the organisation's ``locale``, else English (Canada). Documents to a contact use
``numo9.i18n.documents.DocumentLocaleResolver``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.http import HttpRequest
from django.utils import translation

SUPPORTED = ("en-ca", "fr-ca")
DEFAULT = "en-ca"


def normalise_locale(code: str | None) -> str | None:
    """``fr-CA`` / ``fr_CA`` / ``fr`` / ``FR-fr`` → ``fr-ca``; unsupported → None."""
    if not code:
        return None
    tag = code.strip().replace("_", "-").lower()
    if tag in SUPPORTED:
        return tag
    language = tag.split("-")[0]
    for supported in SUPPORTED:
        if supported.split("-")[0] == language:
            return supported
    return None


#: Where a resolved locale came from (``request.locale_source``).
SOURCES = ("user", "cookie", "organisation", "accept_language", "default")


@dataclass(frozen=True)
class ResolvedLocale:
    locale: str
    source: str


def accept_language_locale(header: str | None) -> str | None:
    """The best supported locale of an ``Accept-Language`` header, by quality; None if none."""
    ranked: list[tuple[float, int, str]] = []
    for index, part in enumerate((header or "").split(",")):
        tag, _, quality = part.strip().partition(";q=")
        try:
            weight = float(quality) if quality else 1.0
        except ValueError:
            continue
        if weight > 0 and tag:
            ranked.append((-weight, index, tag))
    for _weight, _index, tag in sorted(ranked):
        chosen = normalise_locale(tag)
        if chosen:
            return chosen
    return None


class LocaleResolver:
    """UI locale precedence (module docstring): user → cookie → organisation → browser → default."""

    def resolve(
        self,
        *,
        user: Any = None,
        cookie: str | None = None,
        organisation: Any = None,
        accept_language: str | None = None,
    ) -> ResolvedLocale:
        if user is not None and getattr(user, "is_authenticated", False):
            chosen = normalise_locale(getattr(user, "locale", None))
            if chosen:
                return ResolvedLocale(chosen, "user")
        chosen = normalise_locale(cookie)
        if chosen:
            return ResolvedLocale(chosen, "cookie")
        if organisation is not None:
            chosen = normalise_locale(getattr(organisation, "default_ui_locale", None))
            if chosen:
                return ResolvedLocale(chosen, "organisation")
        chosen = accept_language_locale(accept_language)
        if chosen:
            return ResolvedLocale(chosen, "accept_language")
        return ResolvedLocale(normalise_locale(settings.LANGUAGE_CODE) or DEFAULT, "default")

    def for_request(self, request: HttpRequest, organisation: Any = None) -> ResolvedLocale:
        return self.resolve(
            user=getattr(request, "user", None),
            cookie=request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME),
            organisation=organisation,
            accept_language=request.headers.get("Accept-Language", ""),
        )


resolver = LocaleResolver()


def request_locale(request: HttpRequest) -> str:
    """The request's locale without the organisation step (the tenant isn't known yet)."""
    return resolver.for_request(request).locale


def locale_for(user: Any = None, organisation: Any = None) -> str:
    """Locale for output without a request: the user's, else the organisation's, else default."""
    for source in (user, organisation):
        chosen = normalise_locale(getattr(source, "locale", None)) if source is not None else None
        if chosen:
            return chosen
    return DEFAULT


def override_for(user: Any = None, organisation: Any = None) -> translation.override:
    """``with override_for(user=u, organisation=o): render_email(...)``."""
    return translation.override(locale_for(user, organisation))
