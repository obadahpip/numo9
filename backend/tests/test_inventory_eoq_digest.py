"""H-11-T16: the weekly reorder digest (A-07) — one notification per organisation with items still
to order, naming the count, the first items, how many use the EOQ and linking to the
suggestions; once per ISO week; off with the setting; nothing when nothing is to order; the
platform job is on the beat schedule and runs."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.inventory.eoq_derive import settings_of
from numo9.inventory.eoq_digest import EVENT, JOB, weekly
from numo9.inventory.models import EoqParameters
from numo9.notifications.models import Notification
from numo9.tenancy.context import org_context
from tests.eoq_helpers import WILSON
from tests.job_helpers import deliver
from tests.reorder_helpers import item, reorder_books, rule, stock, supplier

pytestmark = pytest.mark.django_db
D = Decimal
MONDAY = dt.date(2026, 12, 7)


@pytest.fixture
def books() -> dict[str, Any]:
    books = reorder_books()
    chair = item(books, "CH-100", "Oak dining chair", purchase_price=D("17"))
    supplier(books, chair)
    stock(books, chair, "5")
    rule(books, chair, reorder_point=D(20), reorder_qty=D(48), use_eoq=True)
    with org_context(books["org"]):
        EoqParameters(organisation=books["org"], item=chair, **WILSON).save()
    glue = item(books, "GL-100", "Wood glue", purchase_price=D("3"))
    rule(books, glue, reorder_point=D(10), reorder_qty=D(20))
    healthy = item(books, "SH-010", "Shelf")
    stock(books, healthy, "50")
    rule(books, healthy, reorder_point=D(10), reorder_qty=D(5))
    return books


def notes(books: dict[str, Any]) -> list[Notification]:
    with org_context(books["org"]):
        return list(Notification.objects.filter(title_key="notifications.inventory.reorder"))


def test_one_digest_a_week_with_count_items_eoq_and_link(books: dict[str, Any]) -> None:
    assert weekly(MONDAY) == {"organisations": 1, "sent": 1, "items": 2}
    sent = notes(books)
    assert sent and {n.recipient for n in sent} >= {books["owner"]}
    params = sent[0].body_params
    assert params["count"] == 2 and params["eoq"] == 1
    assert params["items"] == "CH-100, GL-100"
    assert sent[0].link == f"/o/{books['org'].public_id}/inventory/reorder"
    assert sent[0].category == "reminders" and EVENT == "inventory.reorder.digest"
    # Same ISO week (Sunday): nothing more; the next Monday: a new digest.
    assert weekly(MONDAY + dt.timedelta(days=6))["sent"] == 0
    assert len(notes(books)) == len(sent)
    assert weekly(MONDAY + dt.timedelta(days=7))["sent"] == 1


def test_off_or_nothing_to_order_sends_nothing(books: dict[str, Any]) -> None:
    found = settings_of(books["org"])
    found.digest_enabled = False
    with org_context(books["org"]):
        found.save()
    assert weekly(MONDAY) == {"organisations": 1, "sent": 0, "items": 0}
    found.digest_enabled = True
    with org_context(books["org"]):
        found.save()
        from numo9.inventory.models import ReorderRule

        ReorderRule.objects.filter(item__code__in=["CH-100", "GL-100"]).update(reorder_point=0)
    assert weekly(MONDAY)["sent"] == 0 and notes(books) == []


def test_the_weekly_job_is_scheduled_and_runs(books: dict[str, Any], sent: list[Any]) -> None:
    from numo9.celery import app as celery_app
    from numo9.inventory.tasks import reorder_digest
    from numo9.jobs.runtime import start_job

    entry = celery_app.conf.beat_schedule[JOB]
    assert entry["task"] == JOB and entry["schedule"].day_of_week == {1}
    start_job(reorder_digest, key="this-week")
    result = deliver(reorder_digest, sent[0])
    assert result["organisations"] == 1 and result["sent"] == 1
