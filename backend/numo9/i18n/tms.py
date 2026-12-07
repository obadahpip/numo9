"""Translation management system client (X-01-T02, ADR-0021): Weblate's REST API.

Git stays the source of truth: Weblate pulls ``frontend/messages/*.json`` and
``backend/locale/*/LC_MESSAGES/django.po`` from the repository and its bot account opens the
pull requests with translators' changes. Numo9 talks to Weblate for three things only:

- the **bootstrap** (``scripts/i18n/tms_bootstrap.py``): project, components, glossary;
- the **translator workbench** (X-01-T23): read a unit, write its French text and state;
- the **screenshot context** (X-01-T24): upload a screenshot and attach it to keys.

Settings: ``NUMO9_TMS_URL`` (``https://translate.staging.numo9.ca``), ``NUMO9_TMS_TOKEN`` (an API
token of the bot / platform account), ``NUMO9_TMS_PROJECT`` (``numo9``). Without a URL the
client is not configured (``client_from_settings`` returns ``None``) and callers say so instead
of pretending the change was sent.

No Django import at module level: the bootstrap script uses this module outside Django.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote, urlencode

import requests

#: Weblate unit states (``state`` field of /api/units/).
STATE_EMPTY = 0
STATE_NEEDS_EDITING = 10
STATE_TRANSLATED = 20
STATE_APPROVED = 30

#: Numo9 status (ADR-0021) ↔ Weblate state.
STATUS_TO_STATE = {
    "missing": STATE_EMPTY,
    "needs_review": STATE_NEEDS_EDITING,
    "translated": STATE_TRANSLATED,
    "approved": STATE_APPROVED,
}
STATE_TO_STATUS = {value: key for key, value in STATUS_TO_STATE.items()}

#: Weblate language codes of the two locales.
LANGUAGES = {"en-CA": "en_CA", "fr-CA": "fr_CA"}


@dataclass(frozen=True)
class Component:
    """One Weblate component = one catalogue in the repository."""

    slug: str
    name: str
    file_format: str
    filemask: str
    template: str = ""
    new_base: str = ""
    check_flags: str = ""


#: The components of the ``numo9`` project (bootstrap). Paths are relative to the repo root.
COMPONENTS: tuple[Component, ...] = (
    Component(
        slug="frontend",
        name="Web app, website and portal (ICU JSON)",
        file_format="json-nested",
        filemask="frontend/messages/*.json",
        template="frontend/messages/en-CA.json",
        check_flags="icu-message-format",
    ),
    Component(
        slug="backend",
        name="API messages, emails and PDFs (gettext)",
        file_format="po",
        filemask="backend/locale/*/LC_MESSAGES/django.po",
        new_base="backend/locale/en_CA/LC_MESSAGES/django.po",
        check_flags="python-format",
    ),
)


#: The fr-CA glossary (X-02-T04): a Weblate glossary component kept in Weblate (``vcs: local``)
#: and replaced from docs/i18n/glossary_fr-CA.csv by the bootstrap — Git stays the source.
GLOSSARY = Component(
    slug="glossary-fr-ca",
    name="Glossary fr-CA (docs/i18n/glossary_fr-CA.csv)",
    file_format="csv",
    filemask="*.csv",
)


class TMSError(RuntimeError):
    """Weblate answered with an error (or could not be reached)."""


@dataclass
class WeblateClient:
    base_url: str
    token: str
    project: str = "numo9"
    timeout: float = 15.0
    #: Injected for tests: ``(method, url, kwargs) -> requests.Response``-like object.
    transport: Callable[..., Any] | None = field(default=None, repr=False)

    # -------------------------------------------------------------------- low level

    def _url(self, path: str, query: dict[str, Any] | None = None) -> str:
        url = f"{self.base_url.rstrip('/')}/api/{path.lstrip('/')}"
        return f"{url}?{urlencode(query)}" if query else url

    def request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = path if path.startswith("http") else self._url(path)
        headers = {"Authorization": f"Token {self.token}", "Accept": "application/json"}
        headers.update(kwargs.pop("headers", {}))
        send = self.transport or requests.request
        try:
            response = send(method, url, headers=headers, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:  # pragma: no cover - network failure
            raise TMSError(f"{method} {url}: {exc}") from exc
        if response.status_code >= 400:
            raise TMSError(f"{method} {url}: HTTP {response.status_code} {response.text[:300]}")
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def paginate(self, path: str, query: dict[str, Any] | None = None) -> Iterator[dict[str, Any]]:
        url: str | None = self._url(path, query)
        while url:
            page = self.request("GET", url)
            yield from page.get("results", [])
            url = page.get("next")

    # -------------------------------------------------------------------- bootstrap

    def ensure_project(self, name: str, web: str) -> dict[str, Any]:
        try:
            return dict(self.request("GET", f"projects/{self.project}/"))
        except TMSError:
            return dict(
                self.request(
                    "POST", "projects/", json={"name": name, "slug": self.project, "web": web}
                )
            )

    def ensure_component(
        self, component: Component, *, repo: str, branch: str, push: str
    ) -> dict[str, Any]:
        path = f"components/{self.project}/{component.slug}/"
        try:
            return dict(self.request("GET", path))
        except TMSError:
            payload = component_payload(component, repo=repo, branch=branch, push=push)
            return dict(self.request("POST", f"projects/{self.project}/components/", json=payload))

    def ensure_glossary(self) -> dict[str, Any]:
        """The glossary component (created empty, local repository) of the project."""
        path = f"components/{self.project}/{GLOSSARY.slug}/"
        try:
            return dict(self.request("GET", path))
        except TMSError:
            payload = {
                "name": GLOSSARY.name,
                "slug": GLOSSARY.slug,
                "file_format": GLOSSARY.file_format,
                "filemask": GLOSSARY.filemask,
                "vcs": "local",
                "repo": "local:",
                "is_glossary": True,
                "source_language": {"code": LANGUAGES["en-CA"]},
                "manage_units": True,
            }
            return dict(self.request("POST", f"projects/{self.project}/components/", json=payload))

    def upload_glossary(self, csv_bytes: bytes, language: str = "fr-CA") -> dict[str, Any]:
        """Replace the glossary's terms in ``language`` with the CSV (source, target,
        explanation) — POST /api/translations/<project>/<glossary>/<lang>/file/."""
        path = f"translations/{self.project}/{GLOSSARY.slug}/{LANGUAGES[language]}/file/"
        files = {"file": ("glossary_fr-CA.csv", csv_bytes, "text/csv")}
        data = {"method": "replace", "conflicts": "replace-translated"}
        return dict(self.request("POST", path, data=data, files=files) or {})

    # -------------------------------------------------------------------- units (workbench)

    def find_unit(self, component: str, language: str, key: str) -> dict[str, Any] | None:
        """The unit of ``key`` in a component / language (``context`` = JSON key or msgid)."""
        query = {"q": f'context:="{key}"' if component == "frontend" else f'source:="{key}"'}
        path = f"translations/{self.project}/{component}/{language}/units/"
        for unit in self.paginate(path, query):
            return unit
        return None

    def write_unit(self, unit_id: int, target: str, status: str) -> dict[str, Any]:
        """Set the translation and state of a unit (PATCH /api/units/<id>/)."""
        if status not in STATUS_TO_STATE:
            raise ValueError(f"unknown status {status!r}")
        return dict(
            self.request(
                "PATCH",
                f"units/{unit_id}/",
                json={"target": [target], "state": STATUS_TO_STATE[status]},
            )
        )

    # -------------------------------------------------------------------- screenshots

    def upload_screenshot(self, component: str, name: str, png: bytes) -> dict[str, Any]:
        data = {
            "name": name,
            "project_slug": self.project,
            "component_slug": component,
            "language_code": LANGUAGES["en-CA"],
        }
        files = {"image": (f"{quote(name, safe='')}.png", png, "image/png")}
        return dict(self.request("POST", "screenshots/", data=data, files=files))

    def attach_units(self, screenshot_id: int, unit_ids: list[int]) -> None:
        for unit_id in unit_ids:
            self.request(
                "POST", f"screenshots/{screenshot_id}/units/", data={"unit_id": str(unit_id)}
            )


def component_payload(component: Component, *, repo: str, branch: str, push: str) -> dict[str, Any]:
    """POST body of a Weblate component: pulls from ``repo``, pushes to ``push`` via PRs."""
    payload: dict[str, Any] = {
        "name": component.name,
        "slug": component.slug,
        "file_format": component.file_format,
        "filemask": component.filemask,
        "repo": repo,
        "push": push,
        "branch": branch,
        "push_branch": f"weblate/{component.slug}",
        "vcs": "github",  # pushes a branch and opens a pull request with the bot account
        "source_language": {"code": LANGUAGES["en-CA"]},
        "check_flags": component.check_flags,
        "manage_units": False,  # keys are added by developers in Git, never in the TMS
        "edit_template": False,
        "commit_pending_age": 24,
    }
    if component.template:
        payload["template"] = component.template
    if component.new_base:
        payload["new_base"] = component.new_base
    return payload


def client_from_settings() -> WeblateClient | None:
    """The configured client, or ``None`` when ``NUMO9_TMS_URL`` is not set."""
    from django.conf import settings

    url = getattr(settings, "NUMO9_TMS_URL", "")
    if not url:
        return None
    return WeblateClient(
        base_url=url,
        token=getattr(settings, "NUMO9_TMS_TOKEN", ""),
        project=getattr(settings, "NUMO9_TMS_PROJECT", "numo9"),
    )


def dumps(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True)
