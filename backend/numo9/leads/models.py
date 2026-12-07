"""Lead capture models (Q-02-T02) — platform data, not organisation-owned.

``Lead`` — one enquiry sent from the public website: its ``type`` (contact, guided demo, accountant
partnership, newsletter), the visitor's details (only what the form asks: name, email, phone,
company, province, message, preferred demo time), where the visitor came from (first-touch
``utm_*``, ``referral_code``, ``referrer``, ``landing_path`` — Q-02-T06), the **consent record**
(CASL: ``consent_marketing`` / ``consent_newsletter`` box states, ``consent_at`` and
``consent_text_version``, see ``consent.py``), the language for the auto-reply, and the console's
workflow (``status``, ``assigned_to``). ``notified_at`` / ``auto_reply_sent_at`` make the
notification and the auto-reply happen once; ``anonymised_at`` marks a lead whose personal data
the retention job has removed (Q-02-T09).

``LeadRoutingRule`` — who is told about a new lead (Q-02-T04): a rule matches a ``type`` and/or a
``province`` (blank = any) and lists the ``recipients``' addresses. The most specific matching
active rules win (``routing.py``).

Leads hold no organisation's data: both models are on the tenancy allow-list (PLATFORM_MODELS) and
only Platform owner roles read it (``platform.leads.manage``).
"""

from __future__ import annotations

import uuid
from typing import ClassVar

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.accounts.models import Locale
from numo9.orgsettings.validators import Province


class LeadType(models.TextChoices):
    CONTACT = "contact", _("Contact")
    DEMO = "demo", _("Guided demo")
    PARTNER = "partner", _("Accountant partnership")
    NEWSLETTER = "newsletter", _("Newsletter")


class LeadStatus(models.TextChoices):
    NEW = "new", _("New")
    CONTACTED = "contacted", _("Contacted")
    QUALIFIED = "qualified", _("Qualified")
    WON = "won", _("Won")
    LOST = "lost", _("Lost")
    SPAM = "spam", _("Spam")


class PreferredTime(models.TextChoices):
    MORNING = "morning", _("Morning")
    AFTERNOON = "afternoon", _("Afternoon")
    ANY = "any", _("Any time")


class Lead(models.Model):
    """A website enquiry (Q-02): contact, demo, partner or newsletter form — the visitor's
    details, first-touch source (UTM / referral), CASL consent record, status and assignee.
    Platform data."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    type = models.CharField(_("type"), max_length=16, choices=LeadType.choices)
    # ---- the visitor (personal data: minimal, removed by the retention job) ----
    name = models.CharField(_("name"), max_length=150, blank=True)
    email = models.EmailField(_("email"), max_length=254, blank=True)
    phone = models.CharField(_("phone"), max_length=32, blank=True)
    company = models.CharField(_("company"), max_length=200, blank=True)
    province = models.CharField(_("province"), max_length=2, choices=Province.choices, blank=True)
    message = models.TextField(_("message"), max_length=5000, blank=True)
    client_count = models.CharField(
        _("number of clients"),
        max_length=16,
        blank=True,
        help_text=_("Accountant partnership: the firm's approximate number of clients."),
    )
    preferred_time = models.CharField(
        _("preferred time"), max_length=16, choices=PreferredTime.choices, blank=True
    )
    preferred_date = models.DateField(_("preferred date"), null=True, blank=True)
    locale = models.CharField(
        _("language"), max_length=8, choices=Locale.choices, default=Locale.EN_CA
    )
    # ---- source (first touch, Q-02-T06) ----
    utm_source = models.CharField(_("UTM source"), max_length=100, blank=True)
    utm_medium = models.CharField(_("UTM medium"), max_length=100, blank=True)
    utm_campaign = models.CharField(_("UTM campaign"), max_length=100, blank=True)
    utm_term = models.CharField(_("UTM term"), max_length=100, blank=True)
    utm_content = models.CharField(_("UTM content"), max_length=100, blank=True)
    referral_code = models.CharField(_("referral code"), max_length=100, blank=True)
    referrer = models.CharField(_("referring page"), max_length=500, blank=True)
    landing_path = models.CharField(_("landing page"), max_length=300, blank=True)
    # ---- consent (CASL) ----
    consent_marketing = models.BooleanField(
        _("product news consent"),
        default=False,
        help_text=_("Ticked the optional product-news box."),
    )
    consent_newsletter = models.BooleanField(
        _("newsletter consent"), default=False, help_text=_("Ticked the newsletter box.")
    )
    consent_at = models.DateTimeField(
        _("consent given at"),
        null=True,
        blank=True,
        help_text=_("When a consent box was ticked and sent (empty when none was)."),
    )
    consent_text_version = models.CharField(
        _("consent wording version"),
        max_length=32,
        blank=True,
        help_text=_("The version of the consent wording the visitor saw."),
    )
    # ---- workflow ----
    status = models.CharField(
        _("status"), max_length=16, choices=LeadStatus.choices, default=LeadStatus.NEW
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("assigned to"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    notified_at = models.DateTimeField(_("team notified at"), null=True, blank=True)
    auto_reply_sent_at = models.DateTimeField(_("auto-reply sent at"), null=True, blank=True)
    anonymised_at = models.DateTimeField(_("anonymised at"), null=True, blank=True)
    created_at = models.DateTimeField(_("received at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("lead")
        verbose_name_plural = _("leads")
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=["status", "-created_at"], name="leads_status_created"),
            models.Index(fields=["type", "-created_at"], name="leads_type_created"),
            models.Index(
                fields=["created_at"],
                condition=models.Q(anonymised_at__isnull=True),
                name="leads_retention_due",
            ),
        ]
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(type__in=LeadType.values), name="leads_type_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=LeadStatus.values), name="leads_status_valid"
            ),
            # A consent box ticked ⇒ when and which wording are recorded (CASL proof).
            models.CheckConstraint(
                condition=(
                    models.Q(consent_marketing=False, consent_newsletter=False)
                    | (models.Q(consent_at__isnull=False) & ~models.Q(consent_text_version=""))
                ),
                name="leads_consent_recorded",
            ),
            # A newsletter sign-up exists only with express consent.
            models.CheckConstraint(
                condition=~models.Q(type="newsletter") | models.Q(consent_newsletter=True),
                name="leads_newsletter_needs_consent",
            ),
            # An email address is kept until the lead is anonymised.
            models.CheckConstraint(
                condition=models.Q(anonymised_at__isnull=False) | ~models.Q(email=""),
                name="leads_email_until_anonymised",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_type_display()} · {self.public_id}"

    @property
    def source(self) -> str:
        """Short source label for lists: ``google / cpc``, ``ref: CPA-BC`` or ``direct``."""
        if self.utm_source:
            return " / ".join(v for v in (self.utm_source, self.utm_medium) if v)
        if self.referral_code:
            return f"ref: {self.referral_code}"
        return "direct"


class LeadRoutingRule(models.Model):
    """A routing rule for new leads (Q-02-T04): a lead type and / or province and the email
    addresses told about each matching lead. Platform data."""

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(_("name"), max_length=100)
    type = models.CharField(
        _("lead type"),
        max_length=16,
        choices=LeadType.choices,
        blank=True,
        help_text=_("Leave empty to match every type."),
    )
    province = models.CharField(
        _("province"),
        max_length=2,
        choices=Province.choices,
        blank=True,
        help_text=_("Leave empty to match every province (and leads without one)."),
    )
    recipients = ArrayField(
        models.EmailField(max_length=254),
        verbose_name=_("recipients"),
        help_text=_("Email addresses told about each matching lead, separated by commas."),
    )
    active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("type", "province", "name")
        verbose_name = _("lead routing rule")
        verbose_name_plural = _("lead routing rules")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(recipients__len__gte=1), name="leads_rule_has_recipients"
            ),
            models.CheckConstraint(
                condition=models.Q(type="") | models.Q(type__in=LeadType.values),
                name="leads_rule_type_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def matches(self, lead: Lead) -> bool:
        return (not self.type or self.type == lead.type) and (
            not self.province or self.province == lead.province
        )

    @property
    def specificity(self) -> int:
        """2 for a type, 1 for a province: type + province (3) beats type (2) beats province (1)."""
        return (2 if self.type else 0) + (1 if self.province else 0)
