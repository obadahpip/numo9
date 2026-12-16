"""Helpers for the native app's backend tests (Y-01): the first-party client, signing in at the
token endpoint, calling the internal API with the app's bearer token."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlencode

from django.test import Client

from numo9.mobile.auth import client_id, ensure_client
from tests.auth_helpers import PASSWORD

TOKEN_URL = "/oauth/token/"  # noqa: S105 — a path
DEVICES = "/api/v1/mobile/devices"
IPHONE = {
    "device_id": "8F2C1D3E-4B5A-4C6D-8E7F-901A2B3C4D5E",
    "platform": "ios",
    "model": "iPhone 15",
    "os_version": "18.1",
    "app_version": "1.0.0",
    "push_token": "ExponentPushToken[xxxxxxxxxxxxxxxxxxxxxx]",
}
X_CLIENT_IOS = "numo9-mobile/1.0.0 (ios)"


def token_request(data: dict[str, str], client: Client | None = None, **extra: Any) -> Any:
    ensure_client()
    return (client or Client()).post(
        TOKEN_URL, urlencode(data), content_type="application/x-www-form-urlencoded", **extra
    )


def sign_in(email: str = "dana@maple.ca", password: str = PASSWORD, **params: str) -> Any:
    """POST the app's sign-in (password grant) and return the response."""
    data = {
        "grant_type": "password",
        "client_id": client_id(),
        "username": email,
        "password": password,
        **params,
    }
    return token_request(data)


def tokens(email: str = "dana@maple.ca", password: str = PASSWORD, **params: str) -> dict[str, Any]:
    response = sign_in(email, password, **params)
    assert response.status_code == 200, response.content
    body: dict[str, Any] = response.json()
    return body


class App:
    """The app: a test client that sends the bearer token (and the X-Client header)."""

    def __init__(self, access_token: str, x_client: str | None = X_CLIENT_IOS) -> None:
        self.headers: dict[str, Any] = {"HTTP_AUTHORIZATION": f"Bearer {access_token}"}
        if x_client:
            self.headers["HTTP_X_CLIENT"] = x_client
        self.client = Client(enforce_csrf_checks=True)

    def get(self, path: str, **extra: Any) -> Any:
        return self.client.get(path, **self.headers, **extra)

    def post(self, path: str, body: Any = None, **extra: Any) -> Any:
        return self.client.post(
            path, json.dumps(body or {}), content_type="application/json", **self.headers, **extra
        )

    def patch(self, path: str, body: Any = None, **extra: Any) -> Any:
        return self.client.patch(
            path, json.dumps(body or {}), content_type="application/json", **self.headers, **extra
        )

    def delete(self, path: str, **extra: Any) -> Any:
        return self.client.delete(path, **self.headers, **extra)


def signed_in_app(email: str = "dana@maple.ca", **device: Any) -> tuple[App, dict[str, Any]]:
    """Sign in and register the iPhone; returns the app and the device as the API answered."""
    app = App(tokens(email)["access_token"])
    registered = app.post(DEVICES, {**IPHONE, **device})
    assert registered.status_code in (200, 201), registered.content
    return app, registered.json()
