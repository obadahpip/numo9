"""Helpers of the lead-capture tests (Q-02)."""

from __future__ import annotations

from typing import Any

from rest_framework.test import APIClient

from numo9.leads.models import Lead

URL = "/api/public/v1/leads/"


def contact_body(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "type": "contact",
        "name": "Dana Lee",
        "email": "dana@mapleleafcpa.ca",
        "province": "ON",
        "message": "We'd like to move 40 clients.",
        "website": "",
    }
    body.update(overrides)
    return body


def submit(body: dict[str, Any], ip: str = "203.0.113.7", **extra: Any) -> Any:
    return APIClient().post(URL, body, format="json", REMOTE_ADDR=ip, **extra)


def make_lead(**overrides: Any) -> Lead:
    values: dict[str, Any] = {
        "type": "contact",
        "name": "Dana Lee",
        "email": "dana@mapleleafcpa.ca",
        "province": "ON",
        "message": "Hello",
    }
    values.update(overrides)
    return Lead.objects.create(**values)
