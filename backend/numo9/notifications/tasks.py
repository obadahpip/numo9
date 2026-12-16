"""Celery tasks of the notifications app (discovered by ``app.autodiscover_tasks()``)."""

from .dnscheck import check_sending_domains
from .mail import send_email
from .push import check_push_receipts, send_push

__all__ = ["check_push_receipts", "check_sending_domains", "send_email", "send_push"]
