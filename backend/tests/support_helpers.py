"""Shared helpers of the hypercare support tests (T-05H)."""

from __future__ import annotations

import io
from typing import Any

from django.test import Client
from PIL import Image

from numo9.support.tracker import memory_tracker
from numo9.tenancy.models import Organisation
from tests.workspace_helpers import client_org, user

URL = "/api/v1/support/requests"
#: A valid-looking SIN (passes Luhn) — test placeholder, not a real person's.
SIN = "046 454 286"
#: Visa test card number (passes Luhn).
CARD = "4111 1111 1111 1111"


def reset_tracker() -> None:
    tracker = memory_tracker()
    tracker.issues.clear()
    tracker.comments.clear()
    tracker.fail = ""


def reporter(email: str = "reporter@profitex.example") -> tuple[Client, Any, Organisation]:
    person = user(email, name="Rita Reporter")
    organisation = client_org(None, "Maple Bakery Inc.", owner=person)
    browser = Client()
    browser.force_login(person)
    return browser, person, organisation


def png(size: tuple[int, int] = (8, 8)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (200, 30, 30)).save(buffer, format="PNG")
    return buffer.getvalue()


def report(browser: Client, organisation: Organisation | None = None, **fields: Any) -> Any:
    body: dict[str, Any] = {
        "impact": "wrong",
        "title": "Invoice total is wrong",
        "description": "The total doesn't add up.",
        "context": {
            "org": str(organisation.public_id) if organisation else None,
            "route": "/o/x/sales/invoices/new",
            "app_version": "1.4.2",
            "last_error_id": "web-0123456789abcdef",
        },
    }
    body.update(fields)
    return browser.post(URL, body, content_type="application/json")
