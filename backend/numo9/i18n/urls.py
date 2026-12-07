"""Localisation API routes (X-01): the signed-in user's language (``/api/v1/me``)."""

from django.urls import path

from . import api

urlpatterns = [
    path("me", api.MeView.as_view(), name="me"),
]
