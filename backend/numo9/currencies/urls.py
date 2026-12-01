"""Currencies and exchange-rates routes (R-01-T08), under /api/v1/."""

from django.urls import path

from . import api, revaluation_api

ORG = "o/<uuid:org>/"

urlpatterns = [
    path(f"{ORG}currencies", api.CurrencyListView.as_view(), name="currencies"),
    path(f"{ORG}currencies/base", api.BaseCurrencyView.as_view(), name="currencies-base"),
    path(
        f"{ORG}currencies/<str:currency>",
        api.CurrencyDetailView.as_view(),
        name="currency",
    ),
    path(f"{ORG}exchange-rates", api.ExchangeRateListView.as_view(), name="exchange-rates"),
    path(
        f"{ORG}exchange-rates/resolve",
        api.ExchangeRateResolveView.as_view(),
        name="exchange-rates-resolve",
    ),
    path(
        f"{ORG}exchange-rates/<uuid:public_id>",
        api.ExchangeRateDetailView.as_view(),
        name="exchange-rate",
    ),
    # R-02-T07: unrealised exchange revaluation
    path(
        f"{ORG}fx-revaluations",
        revaluation_api.RevaluationListView.as_view(),
        name="fx-revaluations",
    ),
    path(
        f"{ORG}fx-revaluations/preview",
        revaluation_api.RevaluationPreviewView.as_view(),
        name="fx-revaluations-preview",
    ),
    path(
        f"{ORG}fx-revaluations/<uuid:public_id>",
        revaluation_api.RevaluationDetailView.as_view(),
        name="fx-revaluation",
    ),
]
