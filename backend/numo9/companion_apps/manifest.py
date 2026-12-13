"""Companion-app manifests (W-02-T02, ADR-0022): the JSON Schema and its validator.

A manifest says what a Numo9-owned app is and what it may do::

    {"key": "bank", "version": "1.0.0", "publisher": "numo9",
     "name": {"en": "Numo9 Bank", "fr": "Numo9 Banque"}, "description": {"en": …, "fr": …},
     "scopes": ["accounting:read", "bank_statements:write"], "webhooks": [],
     "product_key": "app.bank", "redirect_uris": [], "icon": "bank", "status": "available"}

``validate(data)`` returns **every** problem (empty list = valid), each with the field path, a
stable code and a plain-language message; ``parse(data)`` returns a ``Manifest`` or raises
``ManifestInvalid`` with the problems. Structure comes from ``manifest.schema.json`` (JSON Schema
2020-12); the checks the schema can't express follow:

- ``publisher`` other than ``numo9`` → ``companion_apps.manifest.third_party`` "Only Numo9-owned
  apps can be registered." (no third-party marketplace — also enforced by the database and the
  registration service);
- ``product_key`` must be ``app.<key>``.

What the manifest refers to — scopes in the W-01 catalogue, webhook events, feature keys of the
product — is checked by the scope validator (``scopes.py``, W-02-T07).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from django.utils.translation import gettext as _
from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).with_name("manifest.schema.json")
PUBLISHER = "numo9"

THIRD_PARTY = "companion_apps.manifest.third_party"
INVALID = "companion_apps.manifest.invalid"
REQUIRED = "companion_apps.manifest.required"
UNKNOWN_FIELD = "companion_apps.manifest.unknown_field"
PRODUCT_MISMATCH = "companion_apps.manifest.product_mismatch"
NOT_AN_OBJECT = "companion_apps.manifest.not_an_object"


@dataclass(frozen=True)
class Problem:
    field: str  # dotted path ("name.fr", "webhooks.1.url"), "" for the whole manifest
    code: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"field": self.field, "code": self.code, "message": self.message}


class ManifestInvalid(ValueError):
    def __init__(self, problems: list[Problem]) -> None:
        self.problems = problems
        super().__init__("; ".join(f"{p.field or 'manifest'}: {p.message}" for p in problems))

    def as_list(self) -> list[dict[str, str]]:
        return [p.as_dict() for p in self.problems]


@dataclass(frozen=True)
class Webhook:
    url: str
    events: tuple[str, ...]


@dataclass(frozen=True)
class Manifest:
    key: str
    version: str
    name: dict[str, str]
    description: dict[str, str]
    publisher: str
    scopes: tuple[str, ...]
    webhooks: tuple[Webhook, ...]
    product_key: str
    redirect_uris: tuple[str, ...]
    icon: str
    status: str
    feature_keys: tuple[str, ...] = ()
    included_in_founding: bool = True
    addon_price_monthly: Decimal | None = None
    platforms: tuple[str, ...] = ()
    raw: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    @property
    def events(self) -> tuple[str, ...]:
        return tuple(sorted({e for hook in self.webhooks for e in hook.events}))


@cache
def schema() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return loaded


@cache
def _validator() -> Draft202012Validator:
    Draft202012Validator.check_schema(schema())
    return Draft202012Validator(schema())


def _dotted(parts: Any) -> str:
    return ".".join(str(p + 1) if isinstance(p, int) else str(p) for p in parts)


def _problem(error: Any) -> Problem:
    path = _dotted(error.absolute_path)
    validator = error.validator
    if path == "publisher" or (validator == "const" and path.endswith("publisher")):
        return Problem("publisher", THIRD_PARTY, _("Only Numo9-owned apps can be registered."))
    if validator == "required":
        missing = str(error.message).split("'")[1] if "'" in str(error.message) else ""
        where = f"{path}.{missing}" if path and missing else (missing or path)
        return Problem(where, REQUIRED, _("This field is required."))
    if validator == "additionalProperties":
        return Problem(path, UNKNOWN_FIELD, _("Remove the fields the manifest doesn't define."))
    return Problem(
        path, INVALID, _("This value isn't valid: %(detail)s") % {"detail": error.message}
    )


def load(data: Any) -> Any:
    """``data`` as given (a dict) or parsed from JSON text / bytes."""
    if isinstance(data, bytes):
        data = data.decode("utf-8")
    if isinstance(data, str):
        return json.loads(data)
    return data


def validate(data: Any) -> list[Problem]:
    """Every structural problem of the manifest (module docstring); [] when it is valid."""
    try:
        data = load(data)
    except (ValueError, UnicodeDecodeError):
        return [Problem("", NOT_AN_OBJECT, _("The manifest isn't valid JSON."))]
    if not isinstance(data, dict):
        return [Problem("", NOT_AN_OBJECT, _("The manifest must be a JSON object."))]
    problems = [
        _problem(e) for e in sorted(_validator().iter_errors(data), key=lambda e: e.json_path)
    ]
    publisher = data.get("publisher")
    if publisher is not None and publisher != PUBLISHER:
        problems = [p for p in problems if p.field != "publisher"]
        problems.insert(
            0, Problem("publisher", THIRD_PARTY, _("Only Numo9-owned apps can be registered."))
        )
    key, product = data.get("key"), data.get("product_key")
    if isinstance(key, str) and isinstance(product, str) and product != f"app.{key}":
        problems.append(
            Problem(
                "product_key",
                PRODUCT_MISMATCH,
                _("The product of app %(key)s is app.%(key)s.") % {"key": key},
            )
        )
    unique: dict[tuple[str, str], Problem] = {}
    for problem in problems:
        unique.setdefault((problem.field, problem.code), problem)
    return list(unique.values())


def parse(data: Any) -> Manifest:
    """A valid manifest as a ``Manifest``; ``ManifestInvalid`` listing every problem otherwise."""
    problems = validate(data)
    if problems:
        raise ManifestInvalid(problems)
    raw: dict[str, Any] = load(data)
    price = raw.get("addon_price_monthly")
    return Manifest(
        key=raw["key"],
        version=raw["version"],
        name=dict(raw["name"]),
        description=dict(raw["description"]),
        publisher=raw["publisher"],
        scopes=tuple(raw["scopes"]),
        webhooks=tuple(Webhook(h["url"], tuple(h["events"])) for h in raw["webhooks"]),
        product_key=raw["product_key"],
        redirect_uris=tuple(raw["redirect_uris"]),
        icon=raw["icon"],
        status=raw["status"],
        feature_keys=tuple(raw.get("feature_keys", ())),
        included_in_founding=bool(raw.get("included_in_founding", True)),
        addon_price_monthly=Decimal(price) if price is not None else None,
        platforms=tuple(raw.get("platforms", ())),
        raw=raw,
    )
