"""Shared fixture of the deadline calendar tests (O-04): the seed data they read — the N-13
statutory holiday calendars and the O-04 roll rules — restored when a transactional test elsewhere
flushed the reused test database (seeding is idempotent: missing rows only)."""

from __future__ import annotations

import pytest


@pytest.fixture
def seeded(db: None) -> None:
    from django.apps import apps

    from numo9.deadlines.apps import _seed_after_migrate
    from numo9.holidays.seed import seed_calendars

    seed_calendars()
    _seed_after_migrate(apps.get_app_config("deadlines"))
