"""Settings › Developers routes of the web app (W-01-T27, T28), under
``/api/v1/o/<org>/developers/``: API keys, OAuth apps, webhooks, request log."""

from django.urls import path

from . import settings_api

ORG = "o/<uuid:org>/developers/"

urlpatterns = [
    path(f"{ORG}request-log", settings_api.RequestLogView.as_view(), name="developers-request-log"),
]
