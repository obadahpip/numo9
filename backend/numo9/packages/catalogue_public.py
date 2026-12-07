"""Public catalogue (Q-01-T06): ``GET /api/public/v1/catalogue/`` — anyone, signed in or not.

Everything the public website's Packages & Pricing page (Q-01-T11), the product pages, the
founding counter (T12) and the package recommender (T13) need, in **one** answer:

- ``packages`` — the packages **offered** (active; never drafts or retired ones) in display
  order, each with its products, the free sets every package includes, its user limit, the
  founding flag and the price in force today **per interval** (``month`` / ``year``; whole cents,
  CAD, before GST/HST) with the next scheduled change — the same rows as the public pricing
  answer (U-02-T08, ``packages.public.pricing``);
- ``products`` — every product of the catalogue (main products, free sets, planned companion
  apps) with its kind and status (U-01);
- ``feature_matrix`` — **exactly** the in-app matrix (``catalogue.presenter.feature_matrix``, the
  "Package and features" page and ``GET /api/v1/catalogue/feature-matrix``): the website's matrix
  equals the app's (gap-61, gap-41);
- ``founding`` — the founding counter (U-08: ``total``, ``allocated``, ``remaining``,
  ``complete``) and the packages it applies to.

Texts follow the request's language (``Accept-Language`` / locale cookie). The answer is the same
for everyone, so it is cached for **60 seconds** per language (server cache and
``Cache-Control: public, max-age=60``): a price, package or counter change shows on the website
within a minute (the website's own fetch revalidates every 60 s too, Q-01-T07).

``catalogue_snapshot()`` is the same body for the build-time static fallback
(``manage.py export_public_catalogue``, Q-01-T07).
"""

from __future__ import annotations

from typing import Any

from django.core.cache import cache
from django.utils import timezone, translation
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue import presenter
from numo9.catalogue.drf import CORE, requires_feature
from numo9.catalogue.serializers import FeatureMatrixSerializer
from numo9.rbac.drf import PUBLIC, requires_permission

from .public import PublicPackageSerializer, pricing

CACHE_SECONDS = 60
CACHE_KEY = "packages:public-catalogue:v1:{language}"
#: Version of the answer's shape; the website's snapshot carries it too (Q-01-T07).
SCHEMA_VERSION = 1


def catalogue_body() -> dict[str, Any]:
    """The public catalogue, uncached, in the active language."""
    from numo9.founding.public import counter_body

    priced = pricing()
    counter = counter_body()
    return {
        "version": SCHEMA_VERSION,
        "currency": priced["currency"],
        "tax_behaviour": priced["tax_behaviour"],
        "as_of": priced["as_of"],
        "generated_at": timezone.now(),
        "locale": translation.get_language() or "en-ca",
        "packages": priced["packages"],
        "products": [
            {
                "code": p["code"],
                "name": p["name"],
                "kind": p["kind"],
                "status": p["status"],
                "billable": p["billable"],
            }
            for p in presenter.products()
        ],
        "feature_matrix": presenter.feature_matrix(),
        "founding": {
            **counter,
            "eligible_packages": priced["founding_offer"]["eligible_packages"],
        },
    }


def catalogue_snapshot() -> dict[str, Any]:
    """The serialised public catalogue (JSON-ready), as the API answers it."""
    return dict(PublicCatalogueSerializer(catalogue_body()).data)


def clear_cache() -> None:
    for language in ("en-ca", "fr-ca", "en-CA", "fr-CA"):
        cache.delete(CACHE_KEY.format(language=language))


# ---- OpenAPI ----------------------------------------------------------------------------------


class CatalogueProductSerializer(serializers.Serializer[Any]):
    code = serializers.CharField()
    name = serializers.CharField()
    kind = serializers.CharField(help_text="main, free_set or companion")
    status = serializers.CharField()
    billable = serializers.BooleanField(help_text="False for free product sets")


class CatalogueFoundingSerializer(serializers.Serializer[Any]):
    total = serializers.IntegerField(help_text="Founding places offered (the cap, U-08)")
    allocated = serializers.IntegerField()
    remaining = serializers.IntegerField(help_text="total − allocated")
    complete = serializers.BooleanField(help_text="No place left: 'Founding offer complete'")
    eligible_packages = serializers.ListField(child=serializers.CharField())


class PublicCatalogueSerializer(serializers.Serializer[Any]):
    version = serializers.IntegerField(help_text="Shape version of this answer")
    currency = serializers.CharField()
    tax_behaviour = serializers.CharField(help_text="exclusive: prices are before GST/HST")
    as_of = serializers.DateField(help_text="The day the prices are in force")
    generated_at = serializers.DateTimeField()
    locale = serializers.CharField(help_text="Language of the names and descriptions")
    packages = PublicPackageSerializer(many=True)
    products = CatalogueProductSerializer(many=True)
    feature_matrix = FeatureMatrixSerializer(help_text="Same as the in-app matrix (gap-61)")
    founding = CatalogueFoundingSerializer()


class PublicCatalogueView(APIView):
    authentication_classes: list[type] = []  # the same answer for everyone; no session needed

    @requires_permission(PUBLIC)
    @requires_feature(CORE)  # the public pricing page: no organisation, no product
    @extend_schema(
        operation_id="public_catalogue",
        summary="Packages, products, prices, feature matrix and founding counter (cached 60 s)",
        responses=PublicCatalogueSerializer,
        auth=[],
    )
    def get(self, request: Request) -> Response:
        key = CACHE_KEY.format(language=translation.get_language() or "en-ca")
        body = cache.get(key)
        if body is None:
            body = catalogue_snapshot()
            cache.set(key, body, CACHE_SECONDS)
        response = Response(body)
        response["Cache-Control"] = f"public, max-age={CACHE_SECONDS}"
        return response
