"""Locale middleware (A-10-T14, X-01-T04): activates the request's language (ADR-0021).

``LocaleMiddleware`` — install after ``AuthenticationMiddleware`` (the user's own locale wins)
and before ``TenantContextMiddleware`` (its 404/400 answers are then localised too). Sets
``request.locale`` (``en-ca`` / ``fr-ca``) and ``request.locale_source`` (``user``, ``cookie``,
``accept_language``, ``default``) — DRF views read them through ``request.locale``. Responses
carry ``Content-Language`` and ``Vary: Accept-Language, Cookie``.

``OrganisationLocaleMiddleware`` — install right after ``TenantContextMiddleware``: when the
locale came only from the browser or the default and the request is scoped to an organisation,
the organisation's ``default_ui_locale`` wins (precedence step 3) and is activated.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.http import HttpRequest, HttpResponse
from django.utils import translation
from django.utils.cache import patch_vary_headers

from .locale import resolver


def _apply(request: HttpRequest, locale: str, source: str) -> None:
    holder: Any = request
    holder.locale = locale
    holder.locale_source = source
    holder.LANGUAGE_CODE = translation.get_language()


class LocaleMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        resolved = resolver.for_request(request)
        with translation.override(resolved.locale):
            _apply(request, resolved.locale, resolved.source)
            response = self.get_response(request)
        patch_vary_headers(response, ("Accept-Language", "Cookie"))
        response.headers.setdefault("Content-Language", getattr(request, "locale", resolved.locale))
        return response


class OrganisationLocaleMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        organisation = getattr(request, "organisation", None)
        if organisation is None or getattr(request, "locale_source", None) not in (
            "accept_language",
            "default",
        ):
            return self.get_response(request)
        resolved = resolver.for_request(request, organisation=organisation)
        with translation.override(resolved.locale):
            _apply(request, resolved.locale, resolved.source)
            return self.get_response(request)
