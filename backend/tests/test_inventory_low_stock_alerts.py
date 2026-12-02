"""H-07-T03 — ``LowStockAlert`` + the evaluator on movement commit (on_commit hook) and the
nightly job.

Acceptance: an alert opens when on hand < reorder point; one open alert per item × location (a
second issue below the point opens no second alert); stock back at or above the point resolves
it; a reorder point of zero never alerts; the "available" basis counts reserved stock; nothing is
evaluated for a rolled-back change; the nightly job catches what no movement triggered and sends
one digest per organisation naming each alert once; the job is scheduled and runs."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import connection, transaction

from numo9.inventory.models import AlertStatus, LowStockAlert, ReorderRule, StockLevel
from numo9.inventory.reorder import JOB, evaluate, nightly
from numo9.notifications.models import Notification
from numo9.tenancy.context import org_context
from tests.inventory_books import stock_books
from tests.job_helpers import deliver
from tests.tracking_helpers import record

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def books() -> dict[str, Any]:
    books = stock_books()
    record(books, "chair", "30")  # 30 on hand at Main
    with org_context(books["org"]):
        books["rule"] = ReorderRule(
            organisation=books["org"],
            item=books["chair"],
            location=books["main"],
            reorder_point=D("20"),
            reorder_qty=D("48"),
        )
        books["rule"].save()
    return books


def alerts(books: dict[str, Any], **filters: Any) -> list[LowStockAlert]:
    with org_context(books["org"]):
        return list(LowStockAlert.objects.filter(**filters).order_by("pk"))


def test_table_has_row_level_security() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relrowsecurity FROM pg_class WHERE relname = %s", ["inventory_lowstockalert"]
        )
        assert cursor.fetchone() == (True,)


def test_issue_below_the_point_opens_one_alert_on_commit(
    books: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        record(books, "chair", "-10")  # 20 left: not below 20
    assert callbacks and alerts(books) == []
    with django_capture_on_commit_callbacks(execute=True):
        record(books, "chair", "-6")  # 14 < 20
    (alert,) = alerts(books)
    assert (alert.status, alert.qty, alert.reorder_point) == ("open", D("14"), D("20"))
    assert alert.rule == books["rule"] and alert.basis == "on_hand"
    with django_capture_on_commit_callbacks(execute=True):
        record(books, "chair", "-4")  # 10: still low, the open alert stays the only one
    assert len(alerts(books)) == 1
    with django_capture_on_commit_callbacks(execute=True):
        record(books, "chair", "15")  # 25: back above the point
    (alert,) = alerts(books)
    assert alert.status == AlertStatus.RESOLVED and alert.resolved_at is not None
    with django_capture_on_commit_callbacks(execute=True):
        record(books, "chair", "-10")  # 15: a new alert
    assert [a.status for a in alerts(books)] == ["resolved", "open"]


def test_one_open_alert_per_item_and_location_at_the_database(books: dict[str, Any]) -> None:
    from django.db import IntegrityError

    record(books, "chair", "-20")
    evaluate(books["org"], [(books["chair"].pk, books["main"].pk)])
    with org_context(books["org"]), transaction.atomic(), pytest.raises(IntegrityError):
        LowStockAlert(organisation=books["org"], item=books["chair"], location=books["main"]).save()


def test_reorder_point_zero_never_alerts_and_resolves(books: dict[str, Any]) -> None:
    record(books, "chair", "-25")  # 5 left
    pair = [(books["chair"].pk, books["main"].pk)]
    assert evaluate(books["org"], pair) == {"opened": 1, "resolved": 0}
    with org_context(books["org"]):
        books["rule"].reorder_point = D(0)
        books["rule"].save()
    assert evaluate(books["org"], pair) == {"opened": 0, "resolved": 1}
    assert evaluate(books["org"], pair) == {"opened": 0, "resolved": 0}


def test_available_basis_counts_reserved_stock(books: dict[str, Any]) -> None:
    pair = [(books["chair"].pk, books["main"].pk)]
    with org_context(books["org"]):
        StockLevel.objects.filter(item=books["chair"]).update(qty_reserved=D("12"))
    assert evaluate(books["org"], pair)["opened"] == 0  # on hand 30
    with org_context(books["org"]):
        books["rule"].alert_on = "available"
        books["rule"].save()
    assert evaluate(books["org"], pair)["opened"] == 1  # 30 − 12 = 18 < 20
    assert alerts(books)[0].qty == D("18")


def test_rolled_back_change_is_not_evaluated(
    books: dict[str, Any], django_capture_on_commit_callbacks: Any
) -> None:
    with django_capture_on_commit_callbacks(execute=True) as callbacks:
        try:
            with transaction.atomic():
                record(books, "chair", "-25")
                raise RuntimeError("roll back")
        except RuntimeError:
            pass
    assert callbacks == [] and alerts(books) == []


def test_nightly_catches_up_and_sends_one_digest(books: dict[str, Any]) -> None:
    from numo9.accounts.models import User

    adviser = User.objects.get(email="sam@northstar.ca")
    stain = record(books, "chair", "-15")  # 15 < 20 — the on-commit hook didn't run here
    assert stain.movements and alerts(books) == []
    assert nightly() == {"organisations": 1, "opened": 1, "resolved": 0, "notified": 1}
    with org_context(books["org"]):
        notes = list(Notification.objects.filter(title_key="notifications.inventory.low"))
    assert {n.recipient for n in notes} == {books["owner"], adviser}
    assert notes[0].body_params["count"] == 1 and "CH-100" in notes[0].body_params["items"]
    assert notes[0].link.endswith("/inventory/reorder")
    # Each alert is named once.
    assert nightly() == {"organisations": 1, "opened": 0, "resolved": 0, "notified": 0}


def test_the_nightly_job_is_scheduled_and_runs(books: dict[str, Any], sent: list[Any]) -> None:
    from numo9.celery import app as celery_app
    from numo9.inventory.tasks import low_stock_alerts
    from numo9.jobs.runtime import start_job

    assert celery_app.conf.beat_schedule[JOB]["task"] == JOB
    record(books, "chair", "-11")
    start_job(low_stock_alerts, key="tonight")
    result = deliver(low_stock_alerts, sent[0])
    assert result["organisations"] == 1 and result["notified"] == 1
    assert [a.status for a in alerts(books)] == ["open"]
