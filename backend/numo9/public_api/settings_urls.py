"""Settings › Developers routes of the web app (W-01-T27, T28), under
``/api/v1/o/<org>/developers/``: API keys, OAuth apps, webhooks, request log."""

from django.urls import path

from . import settings_api

ORG = "o/<uuid:org>/developers/"

W = f"{ORG}webhooks/<uuid:public_id>"
api = settings_api

urlpatterns = [
    path(f"{ORG}sandbox", api.SandboxView.as_view(), name="developers-sandbox"),
    path(f"{ORG}request-log", api.RequestLogView.as_view(), name="developers-request-log"),
    path(f"{ORG}scopes", api.ScopesView.as_view(), name="developers-scopes"),
    path(f"{ORG}keys", api.KeyListView.as_view(), name="developers-keys"),
    path(
        f"{ORG}keys/<uuid:public_id>/revoke",
        api.KeyRevokeView.as_view(),
        name="developers-key-revoke",
    ),
    path(f"{ORG}oauth-apps", api.AppListView.as_view(), name="developers-apps"),
    path(
        f"{ORG}oauth-apps/<uuid:public_id>/disable",
        api.AppDisableView.as_view(),
        name="developers-app-disable",
    ),
    path(f"{ORG}webhook-events", api.WebhookEventsView.as_view(), name="developers-webhook-events"),
    path(f"{ORG}webhooks", api.EndpointListView.as_view(), name="developers-webhooks"),
    path(W, api.EndpointDetailView.as_view(), name="developers-webhook"),
    path(f"{W}/secret", api.EndpointSecretView.as_view(), name="developers-webhook-secret"),
    *(
        path(
            f"{W}/{action}",
            api.EndpointActionView.as_view(action=action),
            name=f"developers-webhook-{action}",
        )
        for action in ("rotate", "test", "enable", "disable")
    ),
    path(f"{W}/deliveries", api.DeliveryListView.as_view(), name="developers-webhook-deliveries"),
    path(
        f"{W}/deliveries/<uuid:delivery_id>",
        api.DeliveryDetailView.as_view(),
        name="developers-webhook-delivery",
    ),
    path(
        f"{W}/deliveries/<uuid:delivery_id>/redeliver",
        api.RedeliverView.as_view(),
        name="developers-webhook-redeliver",
    ),
]
