"""Localisation API routes (X-01): my language (``/api/v1/me``), missing-key reports."""

from django.urls import path

from . import api

urlpatterns = [
    path("me", api.MeView.as_view(), name="me"),
    path("i18n/missing-key", api.MissingKeyView.as_view(), name="i18n-missing-key"),
]
