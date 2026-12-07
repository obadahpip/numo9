"""LocaleResolver and the locale middleware (X-01-T04, ADR-0021).

UI precedence: user → numo9_locale cookie → organisation default_ui_locale → Accept-Language →
en-CA. Acceptance: the unit matrix of the 8 precedence cases (user × organisation × browser)
passes; the middleware sets ``request.locale`` and activates Django's translation.
"""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.test import RequestFactory
from django.utils import translation
from rest_framework.test import APIClient

from numo9.accounts.models import Locale, User
from numo9.i18n.locale import LocaleResolver, ResolvedLocale, accept_language_locale
from numo9.i18n.middleware import LocaleMiddleware, OrganisationLocaleMiddleware

FR_USER = SimpleNamespace(is_authenticated=True, locale="fr-ca")
EN_USER = SimpleNamespace(is_authenticated=True, locale="en-ca")
NO_CHOICE_USER = SimpleNamespace(is_authenticated=True, locale="")
ANONYMOUS = SimpleNamespace(is_authenticated=False)
FR_ORG = SimpleNamespace(default_ui_locale="fr-ca")


# The 8 cases: user choice (yes/no) × organisation default (yes/no) × Accept-Language (yes/no).
@pytest.mark.parametrize(
    ("user", "organisation", "accept", "expected"),
    [
        (EN_USER, FR_ORG, "fr-CA,fr;q=0.9", ResolvedLocale("en-ca", "user")),
        (EN_USER, FR_ORG, "", ResolvedLocale("en-ca", "user")),
        (FR_USER, None, "en-CA", ResolvedLocale("fr-ca", "user")),
        (FR_USER, None, "", ResolvedLocale("fr-ca", "user")),
        (ANONYMOUS, FR_ORG, "en-US,en;q=0.8", ResolvedLocale("fr-ca", "organisation")),
        (NO_CHOICE_USER, FR_ORG, "", ResolvedLocale("fr-ca", "organisation")),
        (ANONYMOUS, None, "fr-FR,en;q=0.5", ResolvedLocale("fr-ca", "accept_language")),
        (ANONYMOUS, None, "", ResolvedLocale("en-ca", "default")),
    ],
    ids=[
        "user-org-browser",
        "user-org",
        "user-browser",
        "user-only",
        "org-browser",
        "org-only",
        "browser-only",
        "nothing",
    ],
)
def test_ui_precedence_matrix(user: Any, organisation: Any, accept: str, expected: Any) -> None:
    resolved = LocaleResolver().resolve(
        user=user, organisation=organisation, accept_language=accept
    )
    assert resolved == expected


def test_cookie_is_the_choice_of_a_signed_out_browser() -> None:
    resolver = LocaleResolver()
    assert resolver.resolve(user=ANONYMOUS, cookie="fr-CA", organisation=None) == ResolvedLocale(
        "fr-ca", "cookie"
    )
    # The cookie beats the organisation and the browser; the user beats the cookie.
    english_org = SimpleNamespace(default_ui_locale="en-ca")
    assert resolver.resolve(
        cookie="fr-ca", organisation=english_org, accept_language="en"
    ).source == ("cookie")
    assert resolver.resolve(user=EN_USER, cookie="fr-ca").locale == "en-ca"


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("en;q=0.4, fr;q=0.9", "fr-ca"),  # by quality, not by position
        ("fr;q=0, en", "en-ca"),  # q=0 = not acceptable
        ("de-DE, es", None),
        ("fr-CA;q=abc, en-CA", "en-ca"),  # a malformed quality is skipped
        ("", None),
    ],
)
def test_accept_language_by_quality(header: str, expected: str | None) -> None:
    assert accept_language_locale(header) == expected


@pytest.mark.parametrize("value", ["ar", "de-DE", "fr-CA'; DROP TABLE", "../../etc", "x" * 200])
def test_only_whitelisted_locales_are_ever_activated(value: str) -> None:
    resolved = LocaleResolver().resolve(cookie=value, accept_language=value)
    assert resolved.locale in ("en-ca", "fr-ca")
    if not value.lower().startswith("fr"):
        assert resolved == ResolvedLocale("en-ca", "default")


def _chain(view: Any) -> Any:
    return LocaleMiddleware(lambda request: OrganisationLocaleMiddleware(view)(request))


def test_middleware_sets_request_locale_and_activates_translation() -> None:
    seen: dict[str, Any] = {}

    def view(request: HttpRequest) -> HttpResponse:
        seen.update(
            locale=request.locale,  # type: ignore[attr-defined]
            source=request.locale_source,  # type: ignore[attr-defined]
            active=translation.get_language(),
        )
        return JsonResponse({})

    request = RequestFactory().get("/", HTTP_ACCEPT_LANGUAGE="fr-CA")
    request.user = ANONYMOUS  # type: ignore[assignment]
    response = _chain(view)(request)
    assert seen == {"locale": "fr-ca", "source": "accept_language", "active": "fr-ca"}
    assert response["Content-Language"] == "fr-ca"
    assert "Accept-Language" in response["Vary"]


def test_organisation_default_applies_only_when_the_browser_decided() -> None:
    seen: list[tuple[str, str]] = []

    def view(request: HttpRequest) -> HttpResponse:
        seen.append((request.locale, translation.get_language()))  # type: ignore[attr-defined]
        return JsonResponse({})

    def tenant(view: Any) -> Any:  # stands in for TenantContextMiddleware
        def call(request: HttpRequest) -> HttpResponse:
            request.organisation = FR_ORG  # type: ignore[attr-defined]
            return OrganisationLocaleMiddleware(view)(request)

        return call

    for user, cookie in ((ANONYMOUS, ""), (EN_USER, ""), (ANONYMOUS, "en-CA")):
        request = RequestFactory().get("/", HTTP_ACCEPT_LANGUAGE="en-CA")
        request.user = user  # type: ignore[assignment]
        if cookie:
            request.COOKIES["numo9_locale"] = cookie
        response = LocaleMiddleware(tenant(view))(request)
        assert response["Content-Language"] == seen[-1][0]
    assert seen == [("fr-ca", "fr-ca"), ("en-ca", "en-ca"), ("en-ca", "en-ca")]


@pytest.mark.django_db
def test_api_requests_carry_the_users_locale() -> None:
    user = User.objects.create_user(f"{uuid.uuid4().hex[:8]}@example.ca", name="Élise")
    user.locale = Locale.FR_CA
    user.save()
    client = APIClient()
    client.force_login(user)
    response = client.get("/api/v1/me/organisations", HTTP_ACCEPT_LANGUAGE="en-CA")
    assert response.status_code == 200
    assert response["Content-Language"] == "fr-ca"


@pytest.mark.django_db
def test_profile_locale_is_copied_to_the_web_apps_cookie() -> None:
    """X-01-T10: the web app (which reads numo9_locale) follows the user's profile language."""
    user = User.objects.create_user(f"{uuid.uuid4().hex[:8]}@example.ca", name="Élise")
    user.locale = Locale.FR_CA
    user.save()
    client = APIClient()
    client.force_login(user)
    client.cookies["numo9_locale"] = "en-CA"
    response = client.get("/api/v1/me/organisations")
    cookie = response.cookies["numo9_locale"]
    assert cookie.value == "fr-CA" and cookie["path"] == "/" and not cookie["httponly"]
    client.cookies["numo9_locale"] = "fr-CA"
    assert "numo9_locale" not in client.get("/api/v1/me/organisations").cookies  # already right
    anonymous = APIClient()
    anonymous.cookies["numo9_locale"] = "en-CA"
    assert "numo9_locale" not in anonymous.get("/api/v1/me/organisations").cookies
