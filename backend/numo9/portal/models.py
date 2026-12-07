"""Client portal records (O-05).

Messages (O-05-T10) — one **thread** per subject between an organisation and the practice that
serves it:

- ``PortalThread`` — the organisation (``OrgOwnedModel``: row-level security and the tenant
  sweep apply), the practice it is with (``None``: the organisation's people only — an
  organisation with no practice can still keep notes), the subject, the **participants** (who
  wrote or was added: the people told about new messages) and when the last message came;
- ``PortalMessage`` — a message of a thread: author, **sanitised** plain-text body
  (``sanitise_body``: markup and control characters removed, at most 10,000 characters) and
  A-06 document **attachments** of the same organisation;
- ``PortalThreadRead`` — when a person last read a thread: unread counts are the messages of
  others after it.

Visibility: the organisation's portal members, and the staff of the thread's practice who may
access the organisation (A-01: assigned staff, practice admins); nobody else — see
``messages.py``.
"""

from __future__ import annotations

import html
import re
from typing import Any, ClassVar

import nh3
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.models import OrgOwnedModel, Practice

MAX_BODY = 10_000
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitise_body(text: str) -> str:
    """Plain text only: tags dropped (script / style with their content), entities read back,
    control characters removed, trimmed, at most ``MAX_BODY`` characters."""
    cleaned = nh3.clean(text or "", tags=set(), clean_content_tags={"script", "style"})
    return _CONTROL.sub("", html.unescape(cleaned)).strip()[:MAX_BODY]


class PortalThread(OrgOwnedModel):
    """A message thread between an organisation and its practice in the client portal (O-05-T10):
    subject, participants and when the last message was written."""

    practice = models.ForeignKey(
        Practice,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="portal_threads",
        verbose_name=_("practice"),
    )
    subject = models.CharField(_("subject"), max_length=200)
    participants = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="portal_threads",
        verbose_name=_("participants"),
    )
    last_message_at = models.DateTimeField(_("last message at"), null=True, blank=True)

    class Meta:
        verbose_name = _("portal thread")
        verbose_name_plural = _("portal threads")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=["organisation", "-last_message_at"], name="portal_thread_recent_idx"
            ),
        ]

    def __str__(self) -> str:
        return self.subject


class PortalMessage(OrgOwnedModel):
    """One message of a portal thread (O-05-T10): author, sanitised body and attachments (A-06
    documents)."""

    thread = models.ForeignKey(
        PortalThread, on_delete=models.CASCADE, related_name="messages", verbose_name=_("thread")
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name=_("author"),
    )
    body = models.TextField(_("message"), max_length=MAX_BODY)
    attachments = models.ManyToManyField(
        "files.Document", blank=True, related_name="+", verbose_name=_("attachments")
    )

    class Meta:
        verbose_name = _("portal message")
        verbose_name_plural = _("portal messages")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["thread", "created_at"], name="portal_message_thread_idx"),
        ]

    def __str__(self) -> str:
        return self.body[:40]

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.body = sanitise_body(self.body)
        super().save(*args, **kwargs)


class PortalThreadRead(OrgOwnedModel):
    """When a user last read a portal thread (O-05-T10), for unread counts."""

    thread = models.ForeignKey(
        PortalThread, on_delete=models.CASCADE, related_name="reads", verbose_name=_("thread")
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="+",
        verbose_name=_("person"),
    )
    read_at = models.DateTimeField(_("read at"))

    class Meta:
        verbose_name = _("portal thread read marker")
        verbose_name_plural = _("portal thread read markers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=["thread", "user"], name="portal_thread_read_once"),
        ]

    def __str__(self) -> str:
        return f"{self.thread_id} · {self.user_id}"


class PortalEventType(models.TextChoices):
    """What a portal user can turn on or off, per channel (O-05-T17)."""

    MESSAGES = "messages", _("Messages from your accountant")
    SIGNATURES = "signatures", _("Engagement letters to sign")
    DOCUMENT_REQUESTS = "document_requests", _("Document requests and reminders")
    APPROVALS = "approvals", _("Things waiting for your approval")
    TAX_PAYMENTS = "tax_payments", _("Tax deadlines and tax payments")
    SUBSCRIPTION = "subscription", _("Your Numo9 subscription")


class PortalNotificationPreference(OrgOwnedModel):
    """One portal user's choice for one event type in one organisation (O-05-T17): in the app
    and by email. No row = both on (the A-07 category choices still apply)."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="+",
        verbose_name=_("person"),
    )
    event_type = models.CharField(_("event type"), max_length=32, choices=PortalEventType.choices)
    in_app = models.BooleanField(_("in the app"), default=True)
    email = models.BooleanField(_("by email"), default=True)

    class Meta:
        verbose_name = _("portal notification preference")
        verbose_name_plural = _("portal notification preferences")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=["organisation", "user", "event_type"],
                name="portal_one_preference_per_event_type",
            ),
            models.CheckConstraint(
                condition=models.Q(event_type__in=PortalEventType.values),
                name="portal_preference_event_type_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} · {self.event_type}"
