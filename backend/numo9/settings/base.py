"""Settings shared by every environment. Environment modules import * from here."""

import json
import os
from datetime import timedelta
from pathlib import Path
from typing import Any

from celery.schedules import crontab
from django.utils.translation import gettext_lazy as _

from numo9.jobs.queues import QUEUES
from numo9.security.logging import configure_structlog, logging_config

from .env import env_bool, env_int, env_str, redis_database

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Overridden per environment.
SECRET_KEY = ""
DEBUG = False
ALLOWED_HOSTS: list[str] = []

INSTALLED_APPS = [
    # Project apps first so their templates/static override contrib defaults.
    "numo9.accounts",
    "numo9.i18n",  # localisation commands (X-01-T22: manage.py i18n_report); no models
    "numo9.tenancy",
    # Roles, permission catalogue, approval limits (A-03).
    "numo9.rbac",
    # Printed documents: WeasyPrint Letter template baseline (A-10-T16).
    "numo9.documents",
    # Security baseline: CSRF token endpoint, encrypted fields, log scrubbing (S-03).
    "numo9.security",
    # Background jobs: Celery queues and the worker check task (A-08).
    "numo9.jobs",
    "numo9.audit",
    # Products and feature keys sold in packages (U-01).
    "numo9.catalogue",
    # Packages of products, effective-dated prices and promo codes (U-02).
    "numo9.packages",
    # Subscriptions, entitlement overrides, the entitlement engine and its cache (U-03).
    "numo9.entitlements",
    # General ledger: chart of accounts, GIFI list (C-01); posting engine (C-02).
    "numo9.ledger",
    # Organisation settings, tax registrations, lock dates, numbering (A-05).
    "numo9.orgsettings",
    # Contacts: contact model, people, addresses, duplicate detection (B-01).
    "numo9.contacts",
    # File storage, documents inbox, attachments, inbound email (A-06).
    "numo9.files",
    # Spreadsheet imports: file parser, saved column mappings (B-03).
    "numo9.imports",
    # Notifications: in-app notification centre (A-07).
    "numo9.notifications",
    # Accountant workspace: organisation directory, saved views (V-01).
    "numo9.workspace",
    # Subscription billing with Stripe: events, platform invoices, dunning (U-04).
    "numo9.billing",
    # Platform-owner console (U-06): console API, metrics, impersonation, feature flags.
    "numo9.platform",
    # Bulk edit and bulk actions over a practice's organisations (V-03).
    "numo9.bulk",
    # Practice staff management: list, assignments, suspend/remove, dormant, activity (V-05).
    "numo9.staff",
    # Usage metering: meter(org, key, qty) through a Redis stream → daily aggregates (S-06-T07).
    "numo9.metering",
    "numo9.scale",
    # Production operations (S-04 monitoring, S-05 backups): metrics endpoints, Operations pages.
    "numo9.ops",
    "numo9.demo",
    "numo9.training",  # T-03 training organisation and training library
    "numo9.golive",  # T-05 cut-over checklist and parallel-run report
    "numo9.founding",
    "numo9.search",
    "numo9.banking",
    "numo9.tax",
    "numo9.items",  # D-01-T02 stub; H-01
    "numo9.conversion",  # C-05 conversion balances
    "numo9.sales",  # D-03 invoices
    "numo9.purchases",  # E-01 purchase orders and receipts
    "numo9.reports",  # K-01 report engine
    "numo9.dashboard",  # K-05 organisation dashboard
    "numo9.assurance",  # K-09 exceptions engine
    "numo9.currencies",  # R-01 currencies and rates
    "numo9.projects",  # J-01 projects / engagements
    "numo9.inventory",  # H-03 locations and stock levels; H-04 stock movements
    "numo9.finance",  # FN-01 loan register (Finance module)
    "numo9.timesheets",  # J-02 timesheets
    "numo9.budgets",  # K-04 budgets
    "numo9.sheets",  # L-01 sheets (working papers)
    "numo9.formulas",  # H-11 Formula Registry (ADR-0014)
    "numo9.adjustments",  # K-10 proposed adjustments / adjusted trial balance
    "numo9.packs",  # K-06 management packs and engagement templates
    "numo9.assets",  # I-01 fixed-asset register (Fixed assets & CCA)
    "numo9.capture",  # E-05 receipt and bill capture (OCR)
    "numo9.payroll",  # N-12 CRA payroll tables (Payroll — Canada)
    "numo9.leave",  # M-03 leave management (People: HR)
    "numo9.holidays",  # N-13 statutory holiday calendar (shared reference data)
    "numo9.hrdocs",  # M-05 HR documents & letters (People: HR)
    "numo9.kpis",  # H-13 management-accounting KPIs
    "numo9.people",  # M-01 worker master (People — HR)
    "numo9.corptax",  # G-08 corporate tax computation (tax book)
    "numo9.eft",  # N-06 CPA 005 EFT files (shared: payroll direct deposit, E-06 batches)
    "numo9.yearend",  # N-08 year-end slips T4 / T4A / T5 (Payroll — Canada)
    "numo9.remittances",  # N-07 source-deduction remittances (Payroll — Canada)
    "numo9.roe",  # N-09 Record of Employment data (Payroll — Canada)
    "numo9.public_api",  # W-01 public API v1, OAuth clients, webhooks (ADR-0019)
    "numo9.website_cms",  # Q-03 website CMS (platform data, Django admin + public API)
    "numo9.leads",  # Q-02 lead capture (platform data: website enquiries, console list)
    "numo9.taxproviders",  # P-06 tax-payment provider adapter (ADR-0017)
    "numo9.taxpayments",  # G-09 tax payments (Tax)
    "numo9.practice",  # O-01… practice management: services, engagements (the free Practice set)
    "numo9.deadlines",  # O-04 deadline calendar (the free Practice set; dashboard widget)
    "numo9.payments",  # P-01…P-05 online payments — Stripe Connect (Phase 4)
    "numo9.xero_import",  # T-01 Xero importer — Move to Numo9 (Phase 5)
    "numo9.uat",  # T-02 UAT sign-off sheet (platform data, platform console)
    "numo9.portal",  # O-05 client portal (the free Client portal set)
    "numo9.companion_apps",  # W-02 companion-app registry, Numo9-owned apps only (ADR-0022)
    "numo9.support",  # T-05H hypercare & warranty: Report a problem, SLA, integrity, data fixes
    "numo9.mobile",  # Y-01 native mobile app: devices, first-party OAuth client, config, push
    # Feature flags (U-06-T12): django-waffle with Numo9's flag model (organisations, practices).
    "waffle",
    # Database triggers declared on models, installed by migrations (H-04-T02: append-only stock
    # movements).
    "pgtrigger",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    # OAuth 2.0 provider of the public API (W-01-T06): authorisation code + PKCE, client
    # credentials, rotating refresh tokens.
    "oauth2_provider",
    # Transactional email through the provider's API, delivery webhooks (A-07-T03, T08).
    "anymail",
    # Schedules in the database, run by numo9.jobs.beat.LockedDatabaseScheduler (A-08-T05).
    "django_celery_beat",
    # Sign-up, email verification, login, password reset — JSON API only (A-02).
    "allauth",
    "allauth.account",
    "allauth.headless",
    # TOTP 2FA, recovery codes, trusted browsers (A-02-T05).
    "allauth.mfa",
    # Session registry: every signed-in browser with IP, user agent, last seen; revoke (A-02-T07).
    "allauth.usersessions",
    # Optional social sign-in, Google and Microsoft, behind the auth.social_signin flag (A-02-T16).
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.socialaccount.providers.microsoft",
]

MIDDLEWARE = [
    # Prometheus request metrics (S-04-T04, django-prometheus): first and last, so the latency
    # covers every middleware; served at /metrics/django (numo9.ops.scrape).
    "django_prometheus.middleware.PrometheusBeforeMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Permissions-Policy and a Content-Security-Policy on every response (S-03-T10).
    "numo9.security.headers.SecurityHeadersMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # django-allauth login flow state (A-02-T02).
    "allauth.account.middleware.AccountMiddleware",
    # Session registry: records each session's IP, user agent and last-seen time (A-02-T07).
    "allauth.usersessions.middleware.UserSessionsMiddleware",
    # Native app (Y-01-T14, T33): a first-party OAuth access token signs the request in on the
    # internal API (/api/v1/), and "X-Client: numo9-mobile/<version> (<platform>)" is noted for
    # the audit log; before the 2FA policy, which then applies to app requests too.
    "numo9.mobile.middleware.MobileClientMiddleware",
    # 2FA policy: platform owners and (when their practice requires it) practice admins can't
    # use the API until they enrol (A-02-T06).
    "numo9.accounts.twofactor_policy.TwoFactorEnforcementMiddleware",
    # Impersonation (U-06-T09): inside an open, time-boxed session the request acts as the user
    # (one organisation, blocked endpoints refused); after the 2FA policy (the staff member's).
    "numo9.platform.middleware.ImpersonationMiddleware",
    # Request language (A-10-T14, X-01-T04, ADR-0021): user's locale → numo9_locale cookie →
    # (organisation default, below) → Accept-Language → en-CA; sets request.locale.
    "numo9.i18n.middleware.LocaleMiddleware",
    # Audit context (A-04-T04): request id, client IP, device and the request's user for every
    # audit event; X-Request-ID on every response.
    "numo9.audit.context.AuditContextMiddleware",
    # Active organisation + acting practice into contextvars (A-01-T03); needs request.user.
    "numo9.tenancy.middleware.TenantContextMiddleware",
    # The organisation's default interface language when only the browser decided (X-01-T04).
    "numo9.i18n.middleware.OrganisationLocaleMiddleware",
    # "View as client" (O-05-T16): writes to the organisation refused while practice staff view its
    # portal as the client (read-only, audited); needs the tenant.
    "numo9.portal.viewas.ViewAsReadOnlyMiddleware",
    # Per-organisation rate limit (S-06-T05): token bucket per organisation (needs the tenant).
    "numo9.scale.ratelimit.OrgRateLimitMiddleware",
    # Demo organisations (U-07-T09): a signed-in request keeps the demo alive (last_active_at).
    "numo9.demo.purge.DemoActivityMiddleware",
    # Permission sets cached for one request only — never across requests (A-03-T04).
    "numo9.rbac.resolver.PermissionCacheMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_prometheus.middleware.PrometheusAfterMiddleware",
]
# django-prometheus latency buckets (seconds) around the SLOs: API p95 0.8 s, dashboard 1.5 s,
# report 3 s (docs/operations/slo.md).
PROMETHEUS_LATENCY_BUCKETS = (
    0.05,
    0.1,
    0.25,
    0.5,
    0.8,
    1.0,
    1.5,
    2.0,
    3.0,
    5.0,
    10.0,
    30.0,
    float("inf"),
)

ROOT_URLCONF = "numo9.urls"
WSGI_APPLICATION = "numo9.wsgi.application"
ASGI_APPLICATION = "numo9.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Custom user model (A-02-T01); set before the first migration, never change afterwards.
AUTH_USER_MODEL = "accounts.User"

# Django REST framework (A-01-T06). Secure default: every API method declares the permission
# it needs — a catalogue key, or PUBLIC / AUTHENTICATED — and RequiresPermission enforces it
# (A-03-T05; system check rbac.E001-E004). Organisation-scoped endpoints add
# IsOrgMemberOrAssigned first (404 on foreign data).
REST_FRAMEWORK = {
    # Bearer access tokens of the first-party mobile app (Y-01-T14) first, then the web app's
    # session (CSRF enforced as before) — DRF's defaults otherwise.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "numo9.mobile.auth.MobileTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework.authentication.BasicAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "numo9.rbac.drf.RequiresPermission",
        # Read-only organisation: unsafe methods 402 except billing/exports (U-03-T08).
        "numo9.entitlements.drf.ReadOnlyGuard",
        # Feature key of the organisation's package: 402 naming the product (U-01-T05, U-03).
        "numo9.catalogue.drf.RequiresFeature",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Error bodies carry a stable `code` next to the localised message (A-10-T14).
    "EXCEPTION_HANDLER": "numo9.i18n.exceptions.exception_handler",
}

# OpenAPI 3 schema (A-01-T13), served at /api/schema/ to signed-in users; the typed frontend
# client is generated from `manage.py spectacular`.
SPECTACULAR_SETTINGS = {
    "TITLE": "Numo9 API",
    # The public API v1 has its own document (/api/public/v1/openapi.json, W-01).
    "PREPROCESSING_HOOKS": ["numo9.public_api.openapi.exclude_public_paths"],
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SERVE_PERMISSIONS": ["rest_framework.permissions.IsAuthenticated"],
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "PracticeRoleEnum": "numo9.tenancy.models.PracticeRole",
        "AmountsAreEnum": "numo9.contacts.models.AmountsAre",  # B-01-T06
        "FeatureFlagModeEnum": "numo9.platform.api.FLAG_MODES",  # U-06-T12
        "BulkJobActionEnum": "numo9.bulk.models.BulkAction",  # V-03-T07
        "OrganisationRoleEnum": "numo9.tenancy.models.OrganisationRole",
        "OrganisationStatusEnum": "numo9.tenancy.models.OrganisationStatus",
        "AssignmentRoleEnum": "numo9.tenancy.models.AssignmentRole",
        "RoleScopeEnum": "numo9.rbac.models.RoleScope",
        "MemberKindEnum": "numo9.rbac.serializers.MEMBER_KINDS",
        "InvitationKindEnum": "numo9.tenancy.models.InvitationKind",
        "JobStatusEnum": "numo9.jobs.models.JobStatus",  # A-08-T06
        "JobPurgeStatusEnum": [("dead", "dead"), ("failed", "failed")],  # A-08-T08
        "ProductKindEnum": "numo9.catalogue.models.ProductKind",  # U-01-T09
        "ProductStatusEnum": "numo9.catalogue.models.ProductStatus",  # U-01-T09
        "PackageStatusEnum": "numo9.packages.models.PackageStatus",  # U-02-T07
        "ApprovalDocTypeEnum": "numo9.rbac.models.ApprovalDocumentType",  # A-03-T09
        "NumberingDocTypeEnum": "numo9.orgsettings.models.DocType",  # A-05-T09
        "TermsTypeEnum": "numo9.orgsettings.models.TermsType",  # A-05-T09
        # The registration serializer and its tax-settings input (G-06-T07) share these.
        "RegistrationTypeEnum": "numo9.orgsettings.models.RegistrationType",
        "RegistrationStatusEnum": "numo9.orgsettings.models.RegistrationStatus",
        "BillingIntervalEnum": "numo9.packages.models.BillingInterval",  # U-02-T07
        "PromoKindEnum": "numo9.packages.models.PromoKind",  # U-02-T07
        "PromoDurationEnum": "numo9.packages.models.PromoDuration",  # U-02-T07
        "PromoStatusEnum": "numo9.packages.models.PromoStatus",  # U-02-T07
        "PriceStateEnum": "numo9.packages.serializers.PRICE_STATES",  # U-02-T07
        "BulkActionEnum": "numo9.files.listing.BULK_ACTION_CHOICES",  # A-06-T10
        "DirectoryStatusEnum": "numo9.workspace.models.DirectoryStatus",  # V-01-T05
        "GroupStaffRoleEnum": "numo9.workspace.models.GroupStaffRole",  # V-02-T07
        "TagColourEnum": "numo9.workspace.models.TagColour",  # V-02-T07
        # Feature keys' action (U-01): named once a second "action" choice set exists (A-06-T10).
        "FeatureActionEnum": [("read", "read"), ("write", "write"), ("approve", "approve")],
    },
}

# Entitlement resolver behind RequiresFeature (U-01-T05): a stub allowing every feature key
# until the U-03 engine replaces it.
NUMO9_ENTITLEMENT_RESOLVER = "numo9.entitlements.engine.Engine"
# Packages in the feature matrix (U-01-T09): the packages offered (U-02-T05).
NUMO9_PACKAGE_SOURCE = "numo9.packages.source.OfferedPackages"
# Stripe (U-02-T12 price sync; U-04 billing): the platform account's secret key from the
# secrets file (never in the repo); empty = Stripe sync off (the stub until U-04). STRIPE_API_BASE
# points the client elsewhere (stripe-mock in tests); empty = Stripe's own API.
STRIPE_SECRET_KEY = env_str("STRIPE_SECRET_KEY", "")
STRIPE_API_BASE = env_str("STRIPE_API_BASE", "")
# Billing (U-04-T01): the publishable key the billing page hands to Stripe.js, and the signing
# secret of the webhook endpoint (/webhooks/stripe/) — both from the secrets file; empty = billing
# off (the checkout endpoint answers 503, the webhook refuses every event).
STRIPE_PUBLISHABLE_KEY = env_str("STRIPE_PUBLISHABLE_KEY", "")
STRIPE_WEBHOOK_SECRET = env_str("STRIPE_WEBHOOK_SECRET", "")
# Billing gateway (U-04): a dotted path to a class (tests), or empty = the Stripe API when a key is
# set, otherwise billing off.
NUMO9_BILLING_GATEWAY = ""
# Gateway used by the sync job: a dotted path to a class (tests), or empty = the Stripe API when a
# key is set, otherwise off.
NUMO9_STRIPE_GATEWAY = ""
# Online payments (P-01, ADR-0017): Stripe Connect for organisations' and practices' own customer
# payments, on the platform account (STRIPE_SECRET_KEY). The Connect webhook endpoint
# (/webhooks/stripe/connect/) has its own signing secret; empty = the endpoint refuses every event.
# NUMO9_CONNECT_GATEWAY: a dotted path to a class (tests), or empty = the Stripe API when a key is
# set. Live keys (sk_live_ / rk_live_) are used only where NUMO9_STRIPE_LIVE_ALLOWED is True —
# production settings only (P-01-T05); elsewhere a live key is refused (system check payments.E001
# and no gateway). Application fee in basis points on organisations' / practices' charges: 0 =
# none (ADR-0017 default; a Platform Owner decision).
STRIPE_CONNECT_WEBHOOK_SECRET = env_str("STRIPE_CONNECT_WEBHOOK_SECRET", "")
NUMO9_CONNECT_GATEWAY = ""
NUMO9_STRIPE_LIVE_ALLOWED = False
NUMO9_CONNECT_APPLICATION_FEE_BPS = env_int("NUMO9_CONNECT_APPLICATION_FEE_BPS", 0)
# Prometheus scrape of the online-payments metrics (P-01-T18): GET /metrics/payments with
# "Authorization: Bearer <token>"; empty = the endpoint answers 404.
NUMO9_METRICS_TOKEN = env_str("NUMO9_METRICS_TOKEN", "")
# Console "Operations › Monitoring" (S-04-T12): Prometheus' HTTP API on the monitoring network
# (empty = tiles "unknown") and the bearer token Alertmanager sends to /webhooks/alertmanager
# (empty = the endpoint answers 404).
NUMO9_PROMETHEUS_URL = env_str("NUMO9_PROMETHEUS_URL", "")
NUMO9_ALERT_WEBHOOK_TOKEN = env_str("NUMO9_ALERT_WEBHOOK_TOKEN", "")
# Backup jobs report their runs to /webhooks/backup-report with this bearer token (S-05-T09);
# empty = the endpoint answers 404.
NUMO9_BACKUP_REPORT_TOKEN = env_str("NUMO9_BACKUP_REPORT_TOKEN", "")
# Hypercare support (T-05H-T05/T06): GitHub repository of the tickets, a fine-grained token with
# Issues read/write on it, and the secret of its issues webhook. NUMO9_SUPPORT_TRACKER: "github"
# (default when a token is set), "memory" (tests, development) or "" (not configured: requests
# stay pending in Numo9).
NUMO9_SUPPORT_TRACKER = env_str("NUMO9_SUPPORT_TRACKER", "")
NUMO9_SUPPORT_GITHUB_REPO = env_str("NUMO9_SUPPORT_GITHUB_REPO", "")
NUMO9_SUPPORT_GITHUB_TOKEN = env_str("NUMO9_SUPPORT_GITHUB_TOKEN", "")
NUMO9_SUPPORT_GITHUB_WEBHOOK_SECRET = env_str("NUMO9_SUPPORT_GITHUB_WEBHOOK_SECRET", "")
# Subscriptions as packages see them (U-02-T05, T10): the U-03 subscriptions.
NUMO9_SUBSCRIPTION_SOURCE = "numo9.entitlements.source.Subscriptions"
# Entitlement engine (U-03): package code of trials and demo organisations without a package of
# their own (empty or unknown = every active product).
NUMO9_TRIAL_PACKAGE = env_str("NUMO9_TRIAL_PACKAGE", "")
NUMO9_DEMO_PACKAGE = env_str("NUMO9_DEMO_PACKAGE", "")
# Training library (T-03-T15): published recordings per session id, as JSON —
# {"S01": {"video": "https://…/s01.mp4", "captions": "…/s01.vtt", "transcript": "…/s01.txt"}}.
# A session without an entry shows "recording coming" in Help › Training.
NUMO9_TRAINING_VIDEOS = json.loads(env_str("NUMO9_TRAINING_VIDEOS_JSON", "") or "{}")
# Exemption certificate expiry reminders (B-01-T08): called once per reminder; a log line until
# notifications (A-07) take over.
# Demos one address may open anonymously per hour (U-07-T11); raise it for the k6 creation run.
NUMO9_DEMO_OPEN_PER_HOUR = int(env_str("NUMO9_DEMO_OPEN_PER_HOUR", "10"))
# Perf-only endpoints (S-06-T09 k6 baselines, numo9/scale/api.py): staging/scratch only.
NUMO9_PERF_ENDPOINTS = env_bool("NUMO9_PERF_ENDPOINTS", False)
NUMO9_EXEMPTION_REMINDER_HOOK = "numo9.contacts.exemptions.log_reminder"

# Third-party DRF views without a permission declaration (rbac.E004): dotted path -> why safe.
RBAC_EXEMPT_VIEWS = {
    "drf_spectacular.views.SpectacularAPIView": (
        "OpenAPI schema: no tenant data; SPECTACULAR_SETTINGS limits it to signed-in users"
    ),
}

# Routes that are not organisation-scoped and are therefore skipped by `manage.py tenant_sweep`
# (A-01-T09). Every entry is reviewed: none of these may return one organisation's data.
TENANT_SWEEP_EXEMPT = [
    r"^api/schema/",  # OpenAPI schema (no tenant data)
    r"^api/v1/me/",  # the signed-in user's own memberships (A-01-T13)
    r"^api/v1/me$",  # the signed-in user's own language and time format (X-01-T11)
    r"^api/v1/i18n/missing-key$",  # a report about the app's own catalogue (X-01-T19)
    r"^api/v1/practices$",  # create a practice (A-01-T13)
    r"^api/v1/organisations$",  # create an organisation (A-01-T13)
    r"^api/v1/auth/csrf$",  # CSRF token for the web app (S-03-T01)
    r"^_allauth/",  # sign-up, login, reset, 2FA for the signed-in user only (A-02)
    # Invitations to a practice or an organisation (A-02-T09): not organisation-scoped (practice
    # invitations have none); every object is checked by numo9.tenancy.invitations (404/403).
    r"^api/v1/invitations",
    r"^api/v1/permissions/catalogue$",  # the permission catalogue: same for everyone (A-03-T09)
    r"^api/v1/catalogue/",  # products and feature keys: same for everyone (U-01-T09)
    r"^api/v1/public/",  # public pricing: same for everyone, no sign-in (U-02-T08)
    # Inbound email webhook (A-06-T07): HMAC-signed by the provider; routed by the docs+<token>@
    # address to one organisation, whose context the processing then runs in.
    r"^api/v1/inbound/email$",
    # Email provider delivery webhooks (A-07-T08): basic auth with the webhook secret; events
    # are matched to the logged message, which names its organisation.
    r"^webhooks/email/",
    # The "View invoice" link of an invoice email (D-03a-T12): the signed token names the
    # organisation and the send; the view runs in that organisation's context.
    r"^api/v1/invoice-view/",
    # The public quote link (D-02-T06): the signed token names one quote; no organisation in it.
    r"^api/v1/q/",
    # Stripe webhooks (U-04-T06): signed by Stripe; events name their customer, whose
    # organisation the handlers then act on.
    r"^webhooks/stripe/",
    # Alertmanager notifications (S-04-T12): bearer-token platform incidents, no tenant data.
    r"^webhooks/alertmanager$",
    # Backup job reports (S-05-T09): bearer-token platform records, no tenant data.
    r"^webhooks/backup-report$",
    # Platform console (A-08-T08 job dashboard): no organisation; platform.* permissions only.
    r"^api/v1/platform/",
    # Organisation directory and saved views of a practice (V-01): no organisation in the URL; rows
    # are limited to the organisations the user may access in that practice (numo9.workspace.
    # search.directory_scope), proven by tests/test_workspace_isolation.py.
    r"^api/v1/practice/",
    # Open a demo (U-07-T11): creates a new demo organisation for the caller; no organisation in
    # the URL, nothing of another organisation read.
    r"^api/v1/demo$",
    # Public API v1 (W-01, ADR-0019): no organisation in the URL — the credential (API key or
    # OAuth token) names it; its own sweep calls every public route with Org 2's credential and
    # Org 1's ids (numo9.public_api.sweep, tests/test_public_api_sweep.py).
    r"^api/public/",
    # OAuth 2.0 endpoints of the public API (W-01-T06): the client id names the organisation's
    # client; the consent screen checks the person can open that organisation.
    r"^oauth/",
    # Tax-payment provider webhooks (P-06-T14): HMAC-signed by the provider; the event's payment
    # reference names the tracked payment, whose organisation the processing runs in.
    r"^api/v1/taxpayments/providers/[^/]+/webhook$",
    # Public website catalogue (Q-01-T06): packages, prices, matrix, counter; same for everyone.
    r"^api/public/v1/catalogue/$",
    # Prometheus metrics (P-01-T18): bearer-token scrape of platform-wide counters, no tenant data.
    r"^metrics/",
    # A staff member's iCal feed of deadlines (O-04-T13): the token is the credential and names
    # its practice member; the feed lists only the organisations that member serves.
    r"^ical/",
    # Training library (T-03-T15): the same catalogue for every signed-in person; "watched" is the
    # caller's own flag, no organisation data.
    r"^api/v1/training/",
]

# Header-scoped routes (Phase 7, mobile app): no organisation in the URL — the X-Numo9-Org header
# names the active organisation (TenantContextMiddleware: 404 when the person may not open it).
# `manage.py tenant_sweep` sweeps them like URL-scoped ones, with the organisation in the header
# (numo9.tenancy.sweep, kind "header"). The app's own sweep through its bearer token is
# tests/test_mobile_tenant_sweep.py (`org2-header`, `org1-header+org2-ids`).
TENANT_SWEEP_HEADER_SCOPED = [
    r"^api/v1/mobile/(home|needs-you|loans)$",  # Y-02-T03, Y-02-T04, Y-02-T38
    r"^api/v1/mobile/approvals",  # Y-02 approvals queue + bill detail
    r"^api/v1/documents/upload-sessions",  # Y-02-T32
]

# User-scoped routes (no organisation at all): the signed-in person's own rows only, by
# construction (filtered on request.user); another person's id answers 404. Proven by the tests
# named on each line and by tests/test_mobile_tenant_sweep.py (`org2-owned`, `org1-list`).
TENANT_SWEEP_EXEMPT += [
    # The person's own devices and push preferences (Y-01-T14, Y-01-T27) — test_mobile_devices.py,
    # test_mobile_push.py.
    r"^api/v1/mobile/(devices|preferences)",
    # The app's start-up configuration (Y-01-T15): open before sign-in (versions, links, global
    # flags); an X-Numo9-Org the caller can't open is ignored, never revealed (organisation: null,
    # the global flags only) — tests/test_mobile_config.py
    # (test_flags_per_organisation_for_the_signed_in_person).
    r"^api/v1/mobile/config$",
    # The person's own support requests (T-05H) — filtered on reporter=request.user; the
    # organisation in a new request's context must be one the person can open (400 otherwise).
    r"^api/v1/support/requests",
    # The person's own account-deletion request (Y-02-T44) — user-level, no organisation data.
    r"^api/v1/support/account-deletion$",
    # GitHub issue webhook of the support desk (T-05H): HMAC-signed (404 when no secret is set);
    # updates the support request named by the issue, no organisation data returned.
    r"^webhooks/github$",
    # /api/v1/me/employee/* (Y-03-T03) is covered by ^api/v1/me/ above: the person's own employee
    # record in the X-Numo9-Org organisation; swept per organisation AND per employee (same
    # organisation) by tests/test_mobile_tenant_sweep.py.
]

# ---- Public API v1 (W-01, ADR-0019) ----------------------------------------------------------
# Business routes that must declare a feature key per method (U-01-T07 check_feature_keys): the
# organisation and practice routes, and the public API (W-01-T07).
FEATURE_BUSINESS_ROUTES = [r"^api/v1/o/", r"^api/v1/p/", r"^api/public/v1/"]
# Rate limits (W-01-T09, numo9/public_api/ratelimit.py): per credential and per organisation
# (a package can set limits.public_api_requests_per_minute / public_api_burst).
NUMO9_PUBLIC_API_RATE_LIMIT_ENABLED = env_bool("NUMO9_PUBLIC_API_RATE_LIMIT_ENABLED", True)
NUMO9_PUBLIC_API_KEY_RATE_PER_MINUTE = env_int("NUMO9_PUBLIC_API_KEY_RATE_PER_MINUTE", 3600)
NUMO9_PUBLIC_API_KEY_BURST = env_int("NUMO9_PUBLIC_API_KEY_BURST", 200)
NUMO9_PUBLIC_API_ORG_RATE_PER_MINUTE = env_int("NUMO9_PUBLIC_API_ORG_RATE_PER_MINUTE", 6000)
NUMO9_PUBLIC_API_ORG_BURST = env_int("NUMO9_PUBLIC_API_ORG_BURST", 300)
# Pepper of the API-key hashes (secrets file); empty = derived from SECRET_KEY.
NUMO9_API_KEY_PEPPER = env_str("NUMO9_API_KEY_PEPPER", "")
# Webhooks (W-01-T22 …): endpoints must be public HTTPS addresses; development may allow private
# and loopback hosts (a local webhook sink). Never on in staging or production.
NUMO9_WEBHOOKS_ALLOW_PRIVATE = env_bool("NUMO9_WEBHOOKS_ALLOW_PRIVATE", False)
# Deprecation of a public API major version (W-01-T34, numo9/public_api/versioning.py):
# {"1": {"deprecated_at": ISO, "sunset": ISO ≥ 12 months later}} — empty while v1 is current.
NUMO9_PUBLIC_API_DEPRECATION: dict[str, dict[str, str]] = {}
# OAuth 2.0 (django-oauth-toolkit, W-01-T06): scopes = the public scope catalogue; PKCE (S256)
# required; 1 h access tokens; refresh tokens rotate and a reused one revokes the chain.
# DOT's swappable models, named explicitly (migrations resolve swappable dependencies by them).
OAUTH2_PROVIDER_APPLICATION_MODEL = "oauth2_provider.Application"
OAUTH2_PROVIDER_ACCESS_TOKEN_MODEL = "oauth2_provider.AccessToken"  # noqa: S105 — a model name
OAUTH2_PROVIDER_REFRESH_TOKEN_MODEL = "oauth2_provider.RefreshToken"  # noqa: S105 — a model name
OAUTH2_PROVIDER_ID_TOKEN_MODEL = "oauth2_provider.IDToken"  # noqa: S105 — a model name
OAUTH2_PROVIDER_GRANT_MODEL = "oauth2_provider.Grant"
OAUTH2_PROVIDER = {
    "SCOPES": {
        "accounting:read": "Accounting — read",
        "accounting:write": "Accounting — write",
        "tax:read": "Tax — read",
        "payroll:read": "Payroll — read",
        "inventory:read": "Inventory — read",
        "inventory:write": "Inventory — write",
        "finance:read": "Finance — read",
        "files:write": "Files — upload",
        "webhooks:manage": "Webhooks — manage",
    },
    "DEFAULT_SCOPES": [],
    "PKCE_REQUIRED": True,
    "ACCESS_TOKEN_EXPIRE_SECONDS": 3600,
    "REFRESH_TOKEN_EXPIRE_SECONDS": 30 * 24 * 3600,
    "AUTHORIZATION_CODE_EXPIRE_SECONDS": 60,
    "ROTATE_REFRESH_TOKEN": True,
    "REFRESH_TOKEN_REUSE_PROTECTION": True,
    "ALLOWED_REDIRECT_URI_SCHEMES": [
        s.strip()
        for s in env_str("NUMO9_OAUTH_REDIRECT_SCHEMES", "https,ca.numo9.app").split(",")
        if s.strip()
    ],
    "OAUTH2_VALIDATOR_CLASS": "numo9.public_api.oauth.Numo9OAuth2Validator",
}

# ---- native mobile app (Y-01) --------------------------------------------------------------------
# The app's first-party OAuth client (Y-01-T14): a public client (no secret) created by the data
# migration numo9/mobile/migrations/0002; it signs in with email + password (+ TOTP) at
# /oauth/token/ and its access tokens work on the internal API (/api/v1/) only.
NUMO9_MOBILE_OAUTH_CLIENT_ID = env_str("NUMO9_MOBILE_OAUTH_CLIENT_ID", "numo9-mobile")
# Versions older than these must update before signing in (GET /api/v1/mobile/config, Y-01-T15):
# the defaults until the platform console saves its own (MobileReleasePolicy, no deploy needed).
NUMO9_MOBILE_MIN_VERSION_IOS = env_str("NUMO9_MOBILE_MIN_VERSION_IOS", "1.0.0")
NUMO9_MOBILE_MIN_VERSION_ANDROID = env_str("NUMO9_MOBILE_MIN_VERSION_ANDROID", "1.0.0")
NUMO9_MOBILE_STORE_URL_IOS = env_str(
    "NUMO9_MOBILE_STORE_URL_IOS", "https://apps.apple.com/ca/app/numo9/id0000000000"
)
NUMO9_MOBILE_STORE_URL_ANDROID = env_str(
    "NUMO9_MOBILE_STORE_URL_ANDROID", "https://play.google.com/store/apps/details?id=ca.numo9.app"
)
# Links the app opens (Y-01-T15).
NUMO9_SUPPORT_URL = env_str("NUMO9_SUPPORT_URL", "https://numo9.ca/support")
NUMO9_PRIVACY_URL = env_str("NUMO9_PRIVACY_URL", "https://numo9.ca/privacy")
NUMO9_TERMS_URL = env_str("NUMO9_TERMS_URL", "https://numo9.ca/terms")
NUMO9_STATUS_URL = env_str("NUMO9_STATUS_URL", "https://status.numo9.ca")
# Expo Push API (Y-01-T26): sending and receipts; the access token is optional (Expo's "enhanced
# push security"); empty = no Authorization header.
NUMO9_EXPO_PUSH_URL = env_str("NUMO9_EXPO_PUSH_URL", "https://exp.host/--/api/v2/push/send")
NUMO9_EXPO_RECEIPTS_URL = env_str(
    "NUMO9_EXPO_RECEIPTS_URL", "https://exp.host/--/api/v2/push/getReceipts"
)
NUMO9_EXPO_ACCESS_TOKEN = env_str("NUMO9_EXPO_ACCESS_TOKEN", "")
NUMO9_EXPO_TIMEOUT = float(env_int("NUMO9_EXPO_TIMEOUT", 10))  # seconds per request

# Overridden per environment.
DATABASES: dict[str, Any] = {}
# Reporting reads go to the read replica inside numo9.replica.using_replica() (S-06-T10); without
# a "replica" alias they stay on the primary. Writes and migrations: always "default".
DATABASE_ROUTERS = ["numo9.replica.ReplicaRouter"]

# ---- Security headers and cookies (S-03-T01) -------------------------------------------------
# Same in every environment; the HTTPS-only flags (Secure cookies, HSTS, SSL redirect) are in
# settings/deployed.py for staging and prod.
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
# The web app reads the token from GET /api/v1/auth/csrf, not from the cookie.
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_USE_SESSIONS = False
LANGUAGE_COOKIE_HTTPONLY = False  # the web app reads the locale cookie (A-10-T13)
LANGUAGE_COOKIE_SAMESITE = "Lax"
# Session lifetime: two weeks of inactivity at most; A-02 adds the per-practice idle timeout.
SESSION_COOKIE_AGE = 14 * 24 * 60 * 60

# ---- Logging (S-03-T06) ------------------------------------------------------------------------
# Every log line — Django, libraries, structlog — is scrubbed of SIN, bank and card numbers,
# tokens and passwords (numo9.security.scrubbing). JSON lines in staging/prod, plain text locally.
LOGGING = logging_config(
    json=env_bool("NUMO9_LOG_JSON", False), level=env_str("NUMO9_LOG_LEVEL", "INFO")
)
configure_structlog()

# ---- Field encryption (S-03-T04) ---------------------------------------------------------------
# Key-encryption keys for EncryptedField: JSON {"<key id>": "<base64 32 bytes>"} and the id that
# encrypts new values. Staging/prod read them from the SOPS-encrypted environment (S-03-T03);
# dev/test fall back to a fixed development key (settings/dev.py, settings/test.py).
FIELD_ENCRYPTION_KEYS = env_str("NUMO9_FIELD_ENCRYPTION_KEYS", "")
FIELD_ENCRYPTION_ACTIVE_KEY = env_str("NUMO9_FIELD_ENCRYPTION_ACTIVE_KEY", "")

# ---- Passwords (A-02-T02) ---------------------------------------------------------------------
# Argon2id for every new or changed password; older hashes are upgraded at the next login.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    # Pwned Passwords range API (k-anonymity: only 5 hex characters of the SHA-1 leave the server).
    {"NAME": "numo9.accounts.validators.BreachedPasswordValidator"},
]
BREACHED_PASSWORD_CHECK = env_bool("NUMO9_BREACHED_PASSWORD_CHECK", True)
BREACHED_PASSWORD_API = "https://api.pwnedpasswords.com/range/"  # noqa: S105 — a URL
BREACHED_PASSWORD_TIMEOUT = 3.0  # seconds; the check fails open (logged) when the API is down

# Exchange rates (R-01-T02): the Bank of Canada Valet API (daily FX rates, ~16:30 ET).
NUMO9_FX_BOC_URL = env_str("NUMO9_FX_BOC_URL", "https://www.bankofcanada.ca/valet")
NUMO9_FX_TIMEOUT = float(env_int("NUMO9_FX_TIMEOUT", 15))  # seconds per request

# ---- Authentication: django-allauth headless (A-02) ---------------------------------------------
# allauth for the web app's JSON API (/_allauth/browser/v1/…); Django's ModelBackend still serves
# the admin login.
AUTHENTICATION_BACKENDS = [
    "allauth.account.auth_backends.AuthenticationBackend",
    "django.contrib.auth.backends.ModelBackend",
]
HEADLESS_ONLY = True
HEADLESS_CLIENTS = ("browser",)  # "app" (token) clients arrive with the mobile apps (Phase 7)
# Links in emails open the web app, which calls the API with the key.
FRONTEND_URL = env_str("NUMO9_FRONTEND_URL", "http://localhost:3000").rstrip("/")
# Numo9 Bank reference stub (W-02-T26): a development / demo tool, off unless switched on.
NUMO9_BANK_STUB_ENABLED = env_bool("NUMO9_BANK_STUB_ENABLED", False)
# Public website (Q-01 / Q-03): where CMS previews open and the revalidation webhook is sent.
NUMO9_WEBSITE_URL = env_str("NUMO9_WEBSITE_URL", FRONTEND_URL).rstrip("/")
# On-publish revalidation webhook (Q-03-T09): HMAC secret shared with the website (empty = not
# sent, development) and its address (empty = <NUMO9_WEBSITE_URL>/api/cms/revalidate).
NUMO9_CMS_REVALIDATE_SECRET = env_str("NUMO9_CMS_REVALIDATE_SECRET", "")
NUMO9_CMS_REVALIDATE_URL = env_str("NUMO9_CMS_REVALIDATE_URL", "")
# Server-side analytics goals (Q-04-T09): the Plausible-compatible events endpoint
# (https://stats.<domain>/api/event; empty = off) and the site name events are filed under.
NUMO9_ANALYTICS_EVENTS_URL = env_str("NUMO9_ANALYTICS_EVENTS_URL", "")
NUMO9_ANALYTICS_DOMAIN = env_str("NUMO9_ANALYTICS_DOMAIN", "")
HEADLESS_FRONTEND_URLS = {
    "account_confirm_email": f"{FRONTEND_URL}/verify/{{key}}",
    "account_reset_password": f"{FRONTEND_URL}/reset",
    "account_reset_password_from_key": f"{FRONTEND_URL}/reset/{{key}}",
    "account_signup": f"{FRONTEND_URL}/signup",
    "socialaccount_login_error": f"{FRONTEND_URL}/login?social=error",
}
ACCOUNT_ADAPTER = "numo9.accounts.adapter.AccountAdapter"
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_LOGIN_METHODS = {"email"}
# 4-field sign-up: path, name, email, password (+ practice or organisation name for the path).
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*"]
ACCOUNT_SIGNUP_FORM_CLASS = "numo9.accounts.forms.SignupForm"
ACCOUNT_EMAIL_VERIFICATION = "mandatory"  # unverified users cannot log in
ACCOUNT_EMAIL_CONFIRMATION_EXPIRE_DAYS = 3
ACCOUNT_LOGIN_ON_EMAIL_CONFIRMATION = True
ACCOUNT_UNIQUE_EMAIL = True
# Same answer whether or not an email is registered (sign-up sends the owner a notice instead).
ACCOUNT_PREVENT_ENUMERATION = True
ACCOUNT_EMAIL_SUBJECT_PREFIX = "Numo9 · "
# Password reset (A-02-T04): the emailed link is valid for one hour and works once (the token is
# bound to the password hash); setting a new password ends every session of the user (Django's
# session auth hash) and the user signs in again with the new password.
PASSWORD_RESET_TIMEOUT = 60 * 60
ACCOUNT_LOGIN_ON_PASSWORD_RESET = False
# Login rate limits (A-02-T03): every login attempt and every failed attempt per IP. A limited
# request gets 429. Counters live in the cache (Redis in staging/prod, settings/deployed.py).
ACCOUNT_RATE_LIMITS = {
    "login": "20/m/ip",
    "login_failed": "20/m/ip",  # per account: the lockout below
}
# Brute-force protection (S-03-T07, numo9/security/bruteforce.py): 10 failed logins for one
# address lock it for 15 minutes; after 5 failures a CAPTCHA token is required when a verifier
# is configured (dotted path to verify(token, remote_ip) -> bool; the provider arrives in Q-02).
NUMO9_LOGIN_LOCKOUT_THRESHOLD = 10
NUMO9_LOGIN_LOCKOUT_SECONDS = 15 * 60
NUMO9_LOGIN_CAPTCHA_AFTER = 5
NUMO9_CAPTCHA_VERIFIER = env_str("NUMO9_CAPTCHA_VERIFIER", "")
# CAPTCHA provider (Q-02-T03, data-residency register SP-06): the verifier above is
# "numo9.security.captcha.turnstile" (Cloudflare Turnstile) or "numo9.security.captcha.hcaptcha";
# its secret key here. The website gets the matching public site key (NUMO9_CAPTCHA_SITE_KEY).
NUMO9_CAPTCHA_SECRET = env_str("NUMO9_CAPTCHA_SECRET", "")
NUMO9_CAPTCHA_TIMEOUT_SECONDS = 5
# Lead capture (Q-02): website enquiries accepted per client address per minute (Q-02-T03).
NUMO9_LEADS_RATE_PER_MINUTE = 10
# Who is told about a new lead when no routing rule matches (Q-02-T04): comma-separated addresses
# (the Platform owner inbox); empty = every platform user holding platform.leads.manage.
NUMO9_LEADS_NOTIFY_EMAILS = env_str("NUMO9_LEADS_NOTIFY_EMAILS", "")
# Reply-To of the auto-reply sent to the visitor (Q-02-T05); empty = the default sender.
NUMO9_LEADS_REPLY_TO = env_str("NUMO9_LEADS_REPLY_TO", "")
# Lead retention (Q-02-T09): personal data of leads older than this many months is removed
# (0 = never); leads marked spam are deleted after NUMO9_LEADS_SPAM_RETENTION_DAYS.
NUMO9_LEADS_RETENTION_MONTHS = env_int("NUMO9_LEADS_RETENTION_MONTHS", 24)
NUMO9_LEADS_SPAM_RETENTION_DAYS = env_int("NUMO9_LEADS_SPAM_RETENTION_DAYS", 30)
ACCOUNT_EMAIL_NOTIFICATIONS = True

# ---- Social sign-in (A-02-T16, numo9/accounts/social.py) ----------------------------------------
# Off unless the auth.social_signin flag is on and the provider's credentials are set. Signs in an
# existing account by its verified email; never creates one (sign-up is the 4-field form).
SOCIALACCOUNT_ADAPTER = "numo9.accounts.social.SocialAccountAdapter"
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_STORE_TOKENS = False


def _social_app(prefix: str) -> list[dict[str, str]]:
    client_id = env_str(f"NUMO9_{prefix}_CLIENT_ID", "")
    secret = env_str(f"NUMO9_{prefix}_CLIENT_SECRET", "")
    return [{"client_id": client_id, "secret": secret}] if client_id and secret else []


SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APPS": _social_app("GOOGLE"),
        "SCOPE": ["openid", "email", "profile"],
        "AUTH_PARAMS": {"prompt": "select_account"},
        "OAUTH_PKCE_ENABLED": True,
    },
    "microsoft": {
        "APPS": [{**app, "settings": {"tenant": "common"}} for app in _social_app("MICROSOFT")],
        "SCOPE": ["openid", "email", "profile", "User.Read"],
    },
}

# ---- Two-factor authentication: allauth.mfa (A-02-T05, numo9/accounts/mfa.py) -----------------
MFA_ADAPTER = "numo9.accounts.mfa.MFAAdapter"  # TOTP secrets encrypted with the key ring
MFA_SUPPORTED_TYPES = ["totp", "recovery_codes"]
MFA_TOTP_ISSUER = "Numo9"
MFA_TOTP_PERIOD = 30
MFA_TOTP_DIGITS = 6
MFA_TOTP_TOLERANCE = 1  # accept the previous and next 30-second step (clock skew)
MFA_RECOVERY_CODE_COUNT = 10  # hashed, shown once, each single-use
MFA_RECOVERY_CODES_SHOW_ONCE = True
# "Remember this device for 30 days": a signed cookie bound to the user's password and
# authenticators — changing either invalidates it.
MFA_TRUST_ENABLED = True
MFA_TRUST_COOKIE_AGE = timedelta(days=30)
MFA_TRUST_COOKIE_NAME = "numo9_trusted_device"
# Session registry (A-02-T07): last-seen time kept per session (updated at most every 5 minutes
# by allauth's middleware), shown in Security settings.
USERSESSIONS_TRACK_ACTIVITY = True

# ---- Email (A-07 adds the provider and custom sending domains) ---------------------------------
EMAIL_BACKEND = env_str("DJANGO_EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env_str("DJANGO_EMAIL_HOST", "localhost")
EMAIL_PORT = env_int("DJANGO_EMAIL_PORT", 1025)  # Mailpit in the dev stack
EMAIL_HOST_USER = env_str("DJANGO_EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env_str("DJANGO_EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("DJANGO_EMAIL_USE_TLS", False)
DEFAULT_FROM_EMAIL = env_str("DJANGO_DEFAULT_FROM_EMAIL", "Numo9 <no-reply@numo9.ca>")
# Email provider (A-07-T03): staging/prod set DJANGO_EMAIL_BACKEND to django-anymail's backend
# for the provider chosen in SP-03 (e.g. anymail.backends.postmark.EmailBackend) and its
# settings as ANYMAIL_<NAME> variables (ANYMAIL_POSTMARK_SERVER_TOKEN, ANYMAIL_WEBHOOK_SECRET…);
# every ANYMAIL_* variable becomes a key of ANYMAIL.
ANYMAIL: dict[str, str] = {
    name.removeprefix("ANYMAIL_"): value
    for name, value in os.environ.items()
    if name.startswith("ANYMAIL_") and value
}

# ---- Background jobs: Celery (A-08-T01, numo9/celery.py, docs/architecture/jobs.md) -----------
# Redis is the broker and the result backend: by default the server of REDIS_URL (the shared
# cache uses database 0), broker in database 2 and results in database 3.
CELERY_BROKER_URL = env_str(
    "CELERY_BROKER_URL", redis_database(env_str("REDIS_URL", "redis://localhost:6379/0"), 2)
)
CELERY_RESULT_BACKEND = env_str(
    "CELERY_RESULT_BACKEND", redis_database(env_str("REDIS_URL", "redis://localhost:6379/0"), 3)
)
# Usage metering stream (S-06-T07, numo9/metering): Redis database 4 of REDIS_URL; empty =
# in-process (tests, a dev server without Redis).
METERING_REDIS_URL = env_str(
    "METERING_REDIS_URL", redis_database(env_str("REDIS_URL", "redis://localhost:6379/0"), 4)
)
# Per-organisation rate limit (S-06-T05, numo9/scale/ratelimit.py): 600 requests a minute,
# burst 100, unless the package sets its own; buckets in Redis database 5 of REDIS_URL.
NUMO9_ORG_RATE_LIMIT_ENABLED = env_bool("NUMO9_ORG_RATE_LIMIT_ENABLED", True)
NUMO9_ORG_RATE_PER_MINUTE = env_int("NUMO9_ORG_RATE_PER_MINUTE", 600)
NUMO9_ORG_RATE_BURST = env_int("NUMO9_ORG_RATE_BURST", 100)
NUMO9_RATE_LIMIT_REDIS_URL = env_str(
    "NUMO9_RATE_LIMIT_REDIS_URL",
    redis_database(env_str("REDIS_URL", "redis://localhost:6379/0"), 5),
)
CELERY_RESULT_EXPIRES = timedelta(days=1)  # job outcomes users see are kept in JobRun (A-08-T02)
CELERY_RESULT_EXTENDED = True  # task name, args and queue stored with the result (job dashboard)
# Only JSON crosses the broker: no pickle, so a message can never run code in a worker.
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
CELERY_ENABLE_UTC = True
# At-least-once delivery: a task is acknowledged after it finishes, so a worker that dies
# mid-task leaves the message to be delivered again (idempotency keys, A-08-T03, make the second
# run harmless). One message reserved per worker process: no long job sits behind another.
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TRACK_STARTED = True
# Time limits: the soft limit raises SoftTimeLimitExceeded inside the task (clean up, record
# the failure); the hard limit kills the process. Override per task for long reports.
CELERY_TASK_SOFT_TIME_LIMIT = env_int("CELERY_TASK_SOFT_TIME_LIMIT", 25 * 60)
CELERY_TASK_TIME_LIMIT = env_int("CELERY_TASK_TIME_LIMIT", 30 * 60)
# Redis redelivers an unacknowledged message after the visibility timeout: it must be longer
# than the hard time limit, or a long task would run twice while still running.
CELERY_VISIBILITY_TIMEOUT = env_int("CELERY_VISIBILITY_TIMEOUT", 2 * 60 * 60)
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": CELERY_VISIBILITY_TIMEOUT}
CELERY_RESULT_BACKEND_TRANSPORT_OPTIONS = {"visibility_timeout": CELERY_VISIBILITY_TIMEOUT}
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# Queues: high / default / io / reports (numo9/jobs/queues.py); unnamed tasks go to default.
CELERY_TASK_QUEUES = QUEUES
CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_TASK_DEFAULT_EXCHANGE = "numo9"
CELERY_TASK_DEFAULT_ROUTING_KEY = "default"
CELERY_TASK_CREATE_MISSING_QUEUES = False  # a typo in a queue name fails instead of piling up
CELERY_WORKER_SEND_TASK_EVENTS = True  # job dashboard (A-08-T08)
CELERY_TASK_SEND_SENT_EVENT = True
# Beat (A-08-T05, numo9/jobs/beat.py): schedules in the database (django-celery-beat), one
# execution per schedule tick across every running beat (Redis lock numo9:beat:<name>:<tick>).
CELERY_BEAT_SCHEDULER = "numo9.jobs.beat:LockedDatabaseScheduler"
# Exceptions engine (K-09-T05): an incremental run is queued for every posting.
NUMO9_ASSURANCE_ON_POSTING = env_bool("NUMO9_ASSURANCE_ON_POSTING", True)
JOBS_BEAT_LOCK_URL = env_str("JOBS_BEAT_LOCK_URL", "")  # empty: the broker's Redis
DJANGO_CELERY_BEAT_TZ_AWARE = True
# Job tray event stream (A-08-T06, numo9/jobs/api.py): checks every second, ends after 25 s
# (EventSource reconnects after JOBS_SSE_RETRY_MS) so a stream never holds a server worker long.
JOBS_SSE_POLL_SECONDS = 1.0
JOBS_SSE_MAX_SECONDS = 25.0
JOBS_SSE_RETRY_MS = 2000
# Code-defined schedules, written to the database when beat starts.
CELERY_BEAT_SCHEDULE = {
    # Webhooks (W-01-T23): fan out outbox events and send due deliveries every minute.
    "numo9.public_api.webhooks": {
        "task": "numo9.public_api.webhooks",
        "schedule": crontab(),  # every minute
    },
    # Public API retention (W-01-T10, T27): idempotency records after 24 h, request log 30 days.
    "numo9.public_api.purge": {
        "task": "numo9.public_api.purge",
        "schedule": crontab(minute=29, hour=8),  # 08:29 UTC = 03:29 / 04:29 Toronto
    },
    # Job runs are kept 30 days after they finish (A-08 business rule).
    "numo9.jobs.purge_job_runs": {
        "task": "numo9.jobs.purge_job_runs",
        "schedule": crontab(minute=17, hour=7),  # 07:17 UTC = 02:17 / 03:17 Toronto
    },
    # Demo organisations idle for 30 days are purged (U-07-T09).
    "numo9.demo.purge_inactive": {
        "task": "numo9.demo.purge_inactive",
        "schedule": crontab(minute=53, hour=7),  # 07:53 UTC = 02:53 / 03:53 Toronto
    },
    # Exemption certificate expiry reminders (B-01-T08): 30 days before and once expired.
    "numo9.contacts.exemption_reminders": {
        "task": "numo9.contacts.exemption_reminders",
        "schedule": crontab(minute=23, hour=11),  # 11:23 UTC = 06:23 / 07:23 Toronto
    },
    # Organisation directory (V-01-T03): full rebuild of the summary rows; signals keep them current
    # during the day, this repairs any drift (a missed signal, a provider's late data).
    "numo9.workspace.rebuild_directory": {
        "task": "numo9.workspace.rebuild_directory",
        "schedule": crontab(minute=41, hour=8),  # 08:41 UTC = 03:41 / 04:41 Toronto
    },
    # Push receipts (Y-01-T26): Expo's receipts of pushes sent 15+ minutes ago; a device that is
    # no longer registered loses its push token.
    "numo9.notifications.check_push_receipts": {
        "task": "numo9.notifications.check_push_receipts",
        "schedule": crontab(minute="11,26,41,56"),
    },
    # Sending-domain DNS checks (A-07-T06): new domains until verified, verified ones daily.
    "numo9.notifications.check_sending_domains": {
        "task": "numo9.notifications.check_sending_domains",
        "schedule": crontab(minute="4,19,34,49"),
    },
    # Dunning (U-04-T09): reminders on days 3 and 5, read-only exactly when the grace ends.
    "numo9.billing.run_dunning": {
        "task": "numo9.billing.run_dunning",
        "schedule": crontab(minute="7,22,37,52"),
    },
    # Filing periods (G-03a-T17): 24 months ahead, due soon / overdue recomputed, events emitted.
    "numo9.tax.roll_filing_periods": {
        "task": "numo9.tax.roll_filing_periods",
        "schedule": crontab(minute=29, hour=9),  # 09:29 UTC = 04:29 / 05:29 Toronto
    },
    # Free trial reminders (U-05-T07): 7, 3, 1 days before the end and when it ended — hourly,
    # because organisations' days start at different UTC hours; once per milestone.
    "numo9.entitlements.trial_reminders": {
        "task": "numo9.entitlements.trial_reminders",
        "schedule": crontab(minute=13),
    },
    # Free trial expiry (U-05-T08): read-only within 5 minutes of local 23:59:59 on the last day
    # (the entitlement engine already treats an ended trial as read-only meanwhile).
    "numo9.entitlements.expire_trials": {
        "task": "numo9.entitlements.expire_trials",
        "schedule": crontab(minute="*/5"),
    },
    # Dormant practice staff (V-05-T06): admins alerted on day 60 without a sign-in.
    "numo9.staff.dormant_alerts": {
        "task": "numo9.staff.dormant_alerts",
        "schedule": crontab(minute=23, hour=12),  # 12:23 UTC = 07:23 / 08:23 Toronto
    },
    # Staff activity heatmap (V-05-T07): yesterday and today recounted from the audit log.
    "numo9.staff.aggregate_activity": {
        "task": "numo9.staff.aggregate_activity",
        "schedule": crontab(minute=37),  # hourly: today's squares fill in during the day
    },
    # Exchange rates (R-01-T03): the Bank of Canada publishes by 16:30 ET; the last 7 days are
    # fetched (a missed night, a revised rate), retried with backoff, one alert if all tries fail.
    "numo9.currencies.fetch_rates": {
        "task": "numo9.currencies.fetch_rates",
        "schedule": crontab(minute=13, hour=22),  # 22:13 UTC = 17:13 / 18:13 Toronto
    },
    # Exceptions engine (K-09-T05): every organisation's rules re-evaluated overnight.
    "numo9.assurance.nightly": {
        "task": "numo9.assurance.nightly",
        "schedule": crontab(minute=47, hour=8),  # 08:47 UTC = 03:47 / 04:47 Toronto
    },
    # Automatic reversals (C-03-T09): hourly — organisations' days start at different UTC hours.
    "numo9.ledger.auto_reversals": {
        "task": "numo9.ledger.auto_reversals",
        "schedule": crontab(minute=29),
    },
    # Loan payments (FN-03-T05): hourly — each organisation on its own date; one journal per
    # schedule line however many workers or restarts.
    "numo9.finance.post_loan_payments": {
        "task": "numo9.finance.post_loan_payments",
        "schedule": crontab(minute=33),
    },
    # Interest run (FN-04-T07): hourly — organisations with the automatic run on are charged on
    # the 1st of their own month, up to the month before; the days charged are recorded, so a
    # second run finds nothing.
    "numo9.finance.interest_runs": {
        "task": "numo9.finance.interest_runs",
        "schedule": crontab(minute=41),
    },
    # Depreciation auto-run (I-02-T09): hourly — organisations that turned it on get last month's
    # run once their own date reaches the new month; one run per organisation and period.
    "numo9.assets.depreciation_auto_runs": {
        "task": "numo9.assets.depreciation_auto_runs",
        "schedule": crontab(minute=39),
    },
    # Quote expiry (D-02-T05): hourly — each organisation's local midnight; idempotent.
    "numo9.sales.expire_quotes": {
        "task": "numo9.sales.expire_quotes",
        "schedule": crontab(minute=3),
    },
    # Recurring invoices (D-04-T05): hourly, each organisation on its own date; one invoice per
    # occurrence (the run row), however many workers or restarts.
    "numo9.sales.recurring_invoices": {
        "task": "numo9.sales.recurring_invoices",
        "schedule": crontab(minute=44),
    },
    # Invoice reminders (D-07-T04): hourly — each organisation's sending window in its own time
    # zone; one reminder per invoice and step (the log row), however many runs.
    "numo9.sales.invoice_reminders": {
        "task": "numo9.sales.invoice_reminders",
        "schedule": crontab(minute=14),
    },
    # Recurring bills (E-03-T02): hourly, the shared generator of recurring invoices.
    "numo9.purchases.recurring_bills": {
        "task": "numo9.purchases.recurring_bills",
        "schedule": crontab(minute=47),
    },
    # Stale-dated cheques (E-06-T09): daily, uncleared cheques older than the organisation's days.
    "numo9.purchases.stale_cheques": {
        "task": "numo9.purchases.stale_cheques",
        "schedule": crontab(minute=11, hour=9),  # 09:11 UTC = 04:11 / 05:11 Toronto
    },
    # Recurring journals (C-04-T06): hourly, each organisation on its own date; idempotent.
    "numo9.ledger.recurring_journals": {
        "task": "numo9.ledger.recurring_journals",
        "schedule": crontab(minute=41),
    },
    # Support requests GitHub could not take yet are sent again (T-05H-T05).
    "numo9.support.push_pending": {
        "task": "numo9.support.push_pending",
        "schedule": crontab(minute="*/10"),
    },
    # Nightly integrity check suite (T-05H-T13): every organisation's ledger invariants.
    "numo9.support.integrity_nightly": {
        "task": "numo9.support.integrity_nightly",
        "schedule": crontab(minute=17, hour=9),  # 09:17 UTC = 04:17 / 05:17 Toronto
    },
    # Statutory calendar reminders (T-05H-T31): a statutory-update ticket when preparation starts.
    "numo9.support.statutory_reminders": {
        "task": "numo9.support.statutory_reminders",
        "schedule": crontab(minute=7, hour=13),  # 13:07 UTC = 08:07 / 09:07 Toronto
    },
    # Just-in-time read-only database roles are dropped once expired (T-05H-T07).
    "numo9.support.expire_data_access": {
        "task": "numo9.support.expire_data_access",
        "schedule": crontab(minute="*/15"),
    },
    # Platform metrics (U-06-T05): the day's snapshot for the console's trend charts.
    "numo9.platform.snapshot_metrics": {
        "task": "numo9.platform.snapshot_metrics",
        "schedule": crontab(minute=51, hour=5),  # 05:51 UTC = 00:51 / 01:51 Toronto
    },
    # Audit log partitions (S-06-T04, ADR-0005): current month through month + 3; alarm if missing.
    "numo9.audit.ensure_partitions": {
        "task": "numo9.audit.ensure_partitions",
        "schedule": crontab(minute=3, hour=6),  # 06:03 UTC = 01:03 / 02:03 Toronto
    },
    # Usage metering (S-06-T07): the stream summed into daily aggregates.
    "numo9.metering.aggregate": {
        "task": "numo9.metering.aggregate",
        "schedule": crontab(minute="*"),
    },
    # Downgrades (U-04-T10): moved to the new price in the last hour of the paid period.
    "numo9.billing.apply_changes": {
        "task": "numo9.billing.apply_changes",
        "schedule": crontab(minute="9,24,39,54"),
    },
    # Batch expiry alerts (H-06-T09): batches in stock expiring within the organisation's alert
    # days (default 30), and once expired — each alert once per expiry date.
    "numo9.inventory.expiry_alerts": {
        "task": "numo9.inventory.expiry_alerts",
        "schedule": crontab(minute=21, hour=11),  # 11:21 UTC = 06:21 / 07:21 Toronto
    },
    # Low-stock alerts (H-07-T03): every reorder rule re-evaluated nightly, then one digest per
    # organisation of the items newly below their reorder point.
    "numo9.inventory.low_stock_alerts": {
        "task": "numo9.inventory.low_stock_alerts",
        "schedule": crontab(minute=37, hour=7),  # 07:37 UTC = 02:37 / 03:37 Toronto
    },
    # Weekly reorder digest (H-11-T16): one notification per organisation with items still to
    # order (EOQ quantities), once per ISO week.
    "numo9.inventory.reorder_digest": {
        "task": "numo9.inventory.reorder_digest",
        "schedule": crontab(minute=43, hour=12, day_of_week=1),  # Mon 12:43 UTC = 07:43 Toronto
    },
    # Inventory analytics (H-09-T05): every organisation's sales facts rebuilt in full (idempotent),
    # the "as of" stamp of the best-sellers figures.
    "numo9.inventory.rebuild_sales_facts": {
        "task": "numo9.inventory.rebuild_sales_facts",
        "schedule": crontab(minute=9, hour=8),  # 08:09 UTC = 03:09 / 04:09 Toronto
    },
    # Daily stock snapshots (H-10-T02): every organisation's closing on hand per item × location
    # through its local yesterday, the last 7 days rebuilt, daily rows older than 3 years
    # compacted to month-ends, monthly partitions kept 3 months ahead.
    "numo9.inventory.stock_snapshots": {
        "task": "numo9.inventory.stock_snapshots",
        "schedule": crontab(minute=27, hour=8),  # 08:27 UTC = 03:27 / 04:27 Toronto
    },
    # Timesheet reminder (Y-03-T23): Fridays, self-service people with time of the week still to
    # submit are reminded once for the week.
    "numo9.people.timesheet_reminders": {
        "task": "numo9.people.timesheet_reminders",
        "schedule": crontab(minute=7, hour=19, day_of_week=5),  # 19:07 UTC = 14:07 / 15:07 Toronto
    },
    # Overnight timer guard (J-02-T11): a timer running 10 hours is reminded once (its stamp).
    "numo9.timesheets.timer_reminders": {
        "task": "numo9.timesheets.timer_reminders",
        "schedule": crontab(minute="2,17,32,47"),
    },
    # Leave year end (M-03-T06): daily — on each organisation's local 1 January the year that
    # ended is closed once (carry-over cap, next year's grants; LeaveYearEnd mark); carried days
    # past their expiry date lapse.
    "numo9.leave.year_end": {
        "task": "numo9.leave.year_end",
        "schedule": crontab(minute=31, hour=8),  # 08:31 UTC = 03:31 / 04:31 Toronto
    },
    # Remittances (N-07-T08): statuses on each organisation's local date (open → due → overdue)
    # and the 7 / 3 / 1-day and overdue reminders, once each — hourly, like trial reminders.
    "numo9.remittances.daily": {
        "task": "numo9.remittances.daily",
        "schedule": crontab(minute=43),
    },
    # Tax-payment provider status poller (P-06-T13): every 5 minutes; each payment carries its own
    # next check (5 min for 24 h, then hourly; none once final).
    "numo9.taxproviders.poll": {
        "task": "numo9.taxproviders.poll",
        "schedule": crontab(minute="*/5"),
    },
    # Tax obligations (G-09-T07): rebuilt from their sources every night (events keep them
    # current during the day); amounts paid never change.
    "numo9.taxpayments.refresh_obligations": {
        "task": "numo9.taxpayments.refresh_obligations",
        "schedule": crontab(minute=7, hour=8),  # 08:07 UTC = 03:07 / 04:07 Toronto
    },
    # Deadline calendar (O-04-T10): every organisation regenerated nightly (events keep it current
    # during the day); duration and changes go to /metrics/deadlines.
    "numo9.deadlines.regenerate_all": {
        "task": "numo9.deadlines.regenerate_all",
        "schedule": crontab(minute=37, hour=8),  # 08:37 UTC = 03:37 / 04:37 Toronto
    },
    # Scheduled tax payments and due reminders (G-09-T20): hourly — organisations' days start at
    # different UTC hours; each payment sent once, each reminder once.
    "numo9.taxpayments.scheduled": {
        "task": "numo9.taxpayments.scheduled",
        "schedule": crontab(minute=19),
    },
    # Records of Employment (N-09-T07): due / overdue ROE reminders on each organisation's local
    # date, once each — hourly.
    "numo9.roe.daily": {
        "task": "numo9.roe.daily",
        "schedule": crontab(minute=47),
    },
    # Year-end slips (N-08-T22): the 30 / 14 / 7 / 1-day and overdue reminders of the slips' due
    # date (last day of February), once each — hourly, on each organisation's local date.
    "numo9.yearend.daily": {
        "task": "numo9.yearend.daily",
        "schedule": crontab(minute=17),
    },
    # Companion-app add-ons (W-02-T11): apply add-on starts / ends from the outbox.
    "numo9.companion_apps.addon_billing": {
        "task": "numo9.companion_apps.addon_billing",
        "schedule": crontab(minute="*/5"),
    },
    # Companion-app versions (W-02-T13): installations past a retired version's deadline.
    "numo9.companion_apps.enforce_retirement": {
        "task": "numo9.companion_apps.enforce_retirement",
        "schedule": crontab(hour=4, minute=17),
    },
    # Lead retention (Q-02-T09): anonymise old leads, delete old spam — daily at 03:41.
    "numo9.leads.retention": {
        "task": "numo9.leads.retention",
        "schedule": crontab(hour=3, minute=41),
    },
    # Website CMS (Q-03-T06): scheduled pages and blog posts go live at their minute.
    "numo9.website_cms.publish_scheduled": {
        "task": "numo9.website_cms.publish_scheduled",
        "schedule": crontab(minute="*"),
    },
    # Recurring engagements (O-02-T09): one engagement per period of each standing engagement of
    # a monthly / quarterly / annual service — daily, idempotent per org:service:period.
    "numo9.practice.recurring_engagements": {
        "task": "numo9.practice.recurring_engagements",
        "schedule": crontab(minute=23, hour=9),  # 09:23 UTC = 04:23 / 05:23 Toronto
    },
    # Document request reminders (O-03-T08): 10 / 5 / 2 days before and 2 / 5 / 10 days after the
    # due date, once per step (DocumentRequestReminder), never after completion or cancellation.
    "numo9.practice.request_reminders": {
        "task": "numo9.practice.request_reminders",
        "schedule": crontab(minute=37, hour=13),  # 13:37 UTC = 08:37 / 09:37 Toronto
    },
    # Staff task generators (O-06-T04): one task per engagement deliverable, deadline due within
    # the practice's lead time and document request with uploads to review — idempotent per source.
    "numo9.practice.task_generators": {
        "task": "numo9.practice.task_generators",
        "schedule": crontab(minute=47, hour=10),  # 10:47 UTC = 05:47 / 06:47 Toronto
    },
    # Online payments (P-01-T12): every 5 minutes, ask Stripe about each connected account (status
    # and reachability) so the status card reads fresh local data and never calls Stripe itself.
    # Automatic collection (P-04-T07): due collections hourly, each organisation on its own date
    # (at most one charge per invoice revision per day — the idempotency key).
    "numo9.payments.auto_collect": {
        "task": "numo9.payments.auto_collect",
        "schedule": crontab(minute=23),
    },
    "numo9.payments.ping_gateways": {
        "task": "numo9.payments.ping_gateways",
        "schedule": crontab(minute="*/5"),
    },
    # Disputes needing a response (P-05-T09): the owners are told within one cycle (15 minutes).
    "numo9.payments.dispute_alerts": {
        "task": "numo9.payments.dispute_alerts",
        "schedule": crontab(minute="*/15"),
    },
}

# ---- File storage and documents inbox (A-06, docs/architecture/files.md) ------------------------
# S3-compatible object storage: Hetzner Object Storage in staging/prod (ADR-0002, buckets from
# S-02-T03), MinIO in the dev stack. Empty endpoint = AWS's default endpoint for the region.
NUMO9_FILES_S3_ENDPOINT_URL = env_str("NUMO9_FILES_S3_ENDPOINT_URL", "")
NUMO9_FILES_S3_REGION = env_str("NUMO9_FILES_S3_REGION", "hel1")
NUMO9_FILES_S3_ACCESS_KEY = env_str("NUMO9_FILES_S3_ACCESS_KEY", "")
NUMO9_FILES_S3_SECRET_KEY = env_str("NUMO9_FILES_S3_SECRET_KEY", "")
NUMO9_FILES_BUCKET = env_str("NUMO9_FILES_BUCKET", "numo9-files")
NUMO9_FILES_QUARANTINE_BUCKET = env_str("NUMO9_FILES_QUARANTINE_BUCKET", "numo9-quarantine")
# Signed download URLs and presigned upload forms live 5 minutes (A-06 business rule).
NUMO9_FILES_SIGNED_URL_SECONDS = env_int("NUMO9_FILES_SIGNED_URL_SECONDS", 300)
# ClamAV daemon (A-06-T04): the clamav service of the stack, INSTREAM over TCP.
NUMO9_CLAMD_HOST = env_str("NUMO9_CLAMD_HOST", "clamav")
NUMO9_CLAMD_PORT = env_int("NUMO9_CLAMD_PORT", 3310)
NUMO9_CLAMD_TIMEOUT = env_int("NUMO9_CLAMD_TIMEOUT", 60)
# Inbound email (A-06-T06/T07): docs+<token>@<NUMO9_INBOUND_DOMAIN>; the provider signs each
# webhook with NUMO9_INBOUND_WEBHOOK_SECRET (HMAC-SHA256). Empty secret = inbound refused.
NUMO9_INBOUND_DOMAIN = env_str("NUMO9_INBOUND_DOMAIN", "in.numo9.ca")
NUMO9_INBOUND_WEBHOOK_SECRET = env_str("NUMO9_INBOUND_WEBHOOK_SECRET", "")
# Tax-payment providers (P-06, ADR-0017): the HTTP timeout of every provider call (seconds) and
# the sandbox provider over HTTP (the provider-stub service of the dev stack; empty = not set up).
NUMO9_TAXPAY_HTTP_TIMEOUT = env_int("NUMO9_TAXPAY_HTTP_TIMEOUT", 10)
NUMO9_TAXPAY_STUB_URL = env_str("NUMO9_TAXPAY_STUB_URL", "")
NUMO9_TAXPAY_STUB_TOKEN = env_str("NUMO9_TAXPAY_STUB_TOKEN", "")
# The bank-file route (P-06-T11) builds files only from payee details the Client confirmed; on in
# development and tests to use the placeholder payees of numo9/taxproviders/data/payees.json.
NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES = env_bool("NUMO9_TAXPAY_ALLOW_UNCONFIRMED_PAYEES", False)
# The production provider (P-06-T12, ADR-0017): empty until the Client chooses one; credentials
# are platform-level (the client certificate and key are file paths mounted as secrets).
NUMO9_TAXPAY_PROVIDER_URL = env_str("NUMO9_TAXPAY_PROVIDER_URL", "")
NUMO9_TAXPAY_PROVIDER_TOKEN = env_str("NUMO9_TAXPAY_PROVIDER_TOKEN", "")
NUMO9_TAXPAY_PROVIDER_CLIENT_CERT = env_str("NUMO9_TAXPAY_PROVIDER_CLIENT_CERT", "")
NUMO9_TAXPAY_PROVIDER_CLIENT_KEY = env_str("NUMO9_TAXPAY_PROVIDER_CLIENT_KEY", "")
# Provider webhook signing secrets (P-06-T14), one per provider key:
# NUMO9_TAXPAY_WEBHOOK_SECRET_<KEY>. Empty = that provider's webhooks are refused (403).
NUMO9_TAXPAY_WEBHOOK_SECRET_STUB = env_str("NUMO9_TAXPAY_WEBHOOK_SECRET_STUB", "")
NUMO9_TAXPAY_WEBHOOK_SECRET_PRODUCTION = env_str("NUMO9_TAXPAY_WEBHOOK_SECRET_PRODUCTION", "")
# Tax payments (G-09-T14): a payment of this amount (CAD) or more needs a fresh TOTP code.
NUMO9_TAXPAY_STEP_UP_THRESHOLD = env_str("NUMO9_TAXPAY_STEP_UP_THRESHOLD", "10000.00")
# Receipt and bill capture (E-05, ADR-0012): the extraction provider that reads documents —
# "onserver" (pdfplumber + Tesseract on Numo9's own servers) unless configured otherwise.
NUMO9_CAPTURE_PROVIDER = env_str("NUMO9_CAPTURE_PROVIDER", "onserver")
# Seconds Tesseract may spend on one page before the reading counts as timed out (retried).
NUMO9_CAPTURE_OCR_TIMEOUT = env_int("NUMO9_CAPTURE_OCR_TIMEOUT", 60)
# Where documents may be sent to be read (ADR-0012 rule 3): region codes of paid readers allowed —
# "eu" per ADR-0002 (Hetzner Helsinki). A paid reader is used only for organisations with the
# platform flag capture.paid_provider, once it is configured here (sub-processor SP-09).
NUMO9_CAPTURE_ALLOWED_REGIONS = tuple(
    r.strip() for r in env_str("NUMO9_CAPTURE_ALLOWED_REGIONS", "eu").split(",") if r.strip()
)
NUMO9_CAPTURE_AZURE_ENDPOINT = env_str("NUMO9_CAPTURE_AZURE_ENDPOINT", "")
NUMO9_CAPTURE_AZURE_KEY = env_str("NUMO9_CAPTURE_AZURE_KEY", "")
NUMO9_CAPTURE_AZURE_REGION = env_str("NUMO9_CAPTURE_AZURE_REGION", "")

# Audit log (A-04-T04): proxies in front of the app whose X-Forwarded-For is trusted for the
# client IP (Caddy in staging/prod: 1). 0 = use REMOTE_ADDR.
NUMO9_TRUSTED_PROXY_COUNT = env_int("NUMO9_TRUSTED_PROXY_COUNT", 0)
# A CDN's client-address header, e.g. "CF-Connecting-IP" behind Cloudflare; empty = not used.
# One helper (numo9.audit.context.client_ip) serves sessions, the audit log and rate limits.
NUMO9_CLIENT_IP_HEADER = env_str("NUMO9_CLIENT_IP_HEADER", "")
# Django admin (website CMS) path, e.g. "manage-3f9c/"; "" = not routed at all.
NUMO9_ADMIN_PATH = env_str("NUMO9_ADMIN_PATH", "admin/")

# Translation management system (X-01-T02, ADR-0021): Weblate on the staging subdomain
# (infra/tms). Empty URL = not configured (the translator workbench says so; nothing is sent).
NUMO9_TMS_URL = env_str("NUMO9_TMS_URL", "")
NUMO9_TMS_TOKEN = env_str("NUMO9_TMS_TOKEN", "")
NUMO9_TMS_PROJECT = env_str("NUMO9_TMS_PROJECT", "numo9")

LANGUAGE_CODE = "en-ca"
LANGUAGES = [("en-ca", _("English (Canada)")), ("fr-ca", _("French (Canada)"))]
# gettext catalogues: backend/locale/<en_CA|fr_CA>/LC_MESSAGES/django.po (S-01-T10); the .mo
# files are compiled at build time (tools/compile_messages.py, A-10-T14), never committed.
LOCALE_PATHS = [BASE_DIR / "locale"]
# Same cookie as the web app's language (A-10-T13); read by numo9.i18n.middleware.
LANGUAGE_COOKIE_NAME = "numo9_locale"
TIME_ZONE = env_str("DJANGO_TIME_ZONE", "America/Toronto")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---- feature flags (U-06-T12) ------------------------------------------------------------------
# django-waffle with numo9.platform.FeatureFlag: on for everyone / off for everyone / by rule
# (organisations, practices, users, a stable percentage of organisations). Unknown flags are off
# and never created by a lookup.
WAFFLE_FLAG_MODEL = "platform.FeatureFlag"
# waffle's own tables without its (swapped-out) flag tables: see numo9/platform/waffle_migrations.
MIGRATION_MODULES = {"waffle": "numo9.platform.waffle_migrations"}
WAFFLE_FLAG_DEFAULT = False
WAFFLE_CREATE_MISSING_FLAGS = False
WAFFLE_LOG_MISSING_FLAGS = None
WAFFLE_CACHE_PREFIX = "numo9:waffle:"
