"""Scope validator of companion-app manifests (W-02-T07, ADR-0022).

Runs on every structurally valid manifest (``registry.lint``) — at registration, at approval
(the catalogues may have changed in between) and in the console's manifest lint:

- every scope is in the W-01 scope catalogue (``numo9.public_api.scopes``) — unknown →
  ``companion_apps.manifest.unknown_scope`` on ``scopes.<n>``;
- a **write** (or manage) scope needs a matching ``write`` feature key of the app's own product
  in ``feature_keys`` (an app that changes data must say which of its capabilities does it) →
  ``companion_apps.manifest.write_needs_feature``;
- every feature key belongs to the app's product (``app.<key>.…``) and, when it already exists
  in the catalogue, to that product → ``companion_apps.manifest.feature_product``;
- an existing product ``app.<key>`` is a companion app (kind ``companion``);
- every webhook event is a subscribable W-01 event → ``companion_apps.manifest.unknown_event``.

``covered(requested, granted)`` is the install-time rule: requested scopes ⊆ the version's.
"""

from __future__ import annotations

from collections.abc import Iterable

from django.utils.translation import gettext as _

from numo9.catalogue.models import FeatureKey, Product, ProductKind
from numo9.public_api.events import SUBSCRIBABLE
from numo9.public_api.scopes import SCOPES

from .manifest import Manifest, Problem

UNKNOWN_SCOPE = "companion_apps.manifest.unknown_scope"
WRITE_NEEDS_FEATURE = "companion_apps.manifest.write_needs_feature"
FEATURE_PRODUCT = "companion_apps.manifest.feature_product"
NOT_COMPANION = "companion_apps.manifest.not_companion"
UNKNOWN_EVENT = "companion_apps.manifest.unknown_event"


def is_write(scope: str) -> bool:
    found = SCOPES.get(scope)
    return found is not None and found.access in ("write", "manage")


def check_manifest(manifest: Manifest) -> list[Problem]:
    problems: list[Problem] = []
    for n, scope in enumerate(manifest.scopes, start=1):
        if scope not in SCOPES:
            problems.append(
                Problem(
                    f"scopes.{n}",
                    UNKNOWN_SCOPE,
                    _("Unknown scope: %(scope)s. Use a scope of the public API catalogue.")
                    % {"scope": scope},
                )
            )
    prefix = f"{manifest.product_key}."
    writes = [k for k in manifest.feature_keys if k.startswith(prefix) and k.endswith(".write")]
    for n, scope in enumerate(manifest.scopes, start=1):
        if is_write(scope) and not writes:
            problems.append(
                Problem(
                    f"scopes.{n}",
                    WRITE_NEEDS_FEATURE,
                    _(
                        "%(scope)s changes data: add a write feature key of %(product)s to "
                        "feature_keys."
                    )
                    % {"scope": scope, "product": manifest.product_key},
                )
            )
    owners = dict(
        FeatureKey.objects.filter(key__in=manifest.feature_keys).values_list("key", "product__code")
    )
    for n, key in enumerate(manifest.feature_keys, start=1):
        if (
            not key.startswith(prefix)
            or owners.get(key, manifest.product_key) != manifest.product_key
        ):
            problems.append(
                Problem(
                    f"feature_keys.{n}",
                    FEATURE_PRODUCT,
                    _("%(key)s isn't a feature key of %(product)s.")
                    % {"key": key, "product": manifest.product_key},
                )
            )
    product = Product.objects.filter(code=manifest.product_key).first()
    if product is not None and product.kind != ProductKind.COMPANION:
        problems.append(
            Problem(
                "product_key",
                NOT_COMPANION,
                _("%(product)s isn't a companion-app product.") % {"product": product.code},
            )
        )
    for h, hook in enumerate(manifest.webhooks, start=1):
        for e, event in enumerate(hook.events, start=1):
            if event not in SUBSCRIBABLE:
                problems.append(
                    Problem(
                        f"webhooks.{h}.events.{e}",
                        UNKNOWN_EVENT,
                        _("Unknown webhook event: %(event)s.") % {"event": event},
                    )
                )
    return problems


def covered(requested: Iterable[str], granted: Iterable[str]) -> bool:
    """True when every requested scope is one of the granted (declared) ones."""
    return set(requested) <= set(granted)


def install() -> None:
    from .registry import LINTERS

    if check_manifest not in LINTERS:
        LINTERS.append(check_manifest)
