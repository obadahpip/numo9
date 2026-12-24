"""Root URL configuration."""

from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView

from numo9.billing.webhooks import stripe_webhook
from numo9.deadlines.ical_views import feed_view as deadlines_ical
from numo9.deadlines.nightly import metrics_view as deadlines_metrics
from numo9.ops.backups import backup_report_webhook
from numo9.ops.business import business_metrics_view
from numo9.ops.monitoring import alertmanager_webhook
from numo9.ops.scrape import django_metrics_view
from numo9.payments.metrics import metrics_view as payments_metrics
from numo9.payments.webhooks import connect_webhook
from numo9.support.webhooks import github_webhook

from .health import healthz

_ADMIN_PATH = str(getattr(settings, "NUMO9_ADMIN_PATH", "admin/")).strip("/")
_ADMIN_PATH = f"{_ADMIN_PATH}/" if _ADMIN_PATH else ""

urlpatterns = [
    path("healthz", healthz, name="healthz"),
    # Online-payments metrics for Prometheus (P-01-T18), bearer token NUMO9_METRICS_TOKEN.
    path("metrics/payments", payments_metrics, name="payments-metrics"),
    # Deadline calendar regeneration metrics (O-04-T10), same bearer token.
    path("metrics/deadlines", deadlines_metrics, name="deadlines-metrics"),
    # A staff member's read-only iCal feed of deadlines (O-04-T13): the token is the credential.
    path("ical/<str:token>.ics", deadlines_ical, name="deadlines-ical"),
    # Django request metrics for Prometheus (S-04-T04, django-prometheus), same bearer token.
    path("metrics/django", django_metrics_view, name="django-metrics"),
    # Business metrics for Prometheus (S-04-T05): posting rate, imports, webhook lag, tax
    # payments, dunning, job queues; same bearer token.
    path("metrics/business", business_metrics_view, name="business-metrics"),
    # Alertmanager notifications → incidents of the console's Monitoring page (S-04-T12);
    # bearer token NUMO9_ALERT_WEBHOOK_TOKEN.
    path("webhooks/alertmanager", alertmanager_webhook, name="alertmanager-webhook"),
    # Backup jobs report each run (S-05-T09); bearer token NUMO9_BACKUP_REPORT_TOKEN.
    path("webhooks/backup-report", backup_report_webhook, name="backup-report-webhook"),
    # GitHub issues → support request status (T-05H-T06); HMAC NUMO9_SUPPORT_GITHUB_WEBHOOK_SECRET.
    path("webhooks/github", github_webhook, name="support-github-webhook"),
    # Django admin (website CMS): at NUMO9_ADMIN_PATH — a non-guessable path in deployed
    # environments, also restricted at the proxy; "" = not routed.
    *([path(_ADMIN_PATH, admin.site.urls)] if _ADMIN_PATH else []),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/v1/", include("numo9.tenancy.urls")),
    path("api/v1/", include("numo9.i18n.urls")),  # my language and region (X-01-T11)
    path("api/v1/", include("numo9.security.urls")),
    path("api/v1/", include("numo9.rbac.urls")),  # roles, assignments, limits (A-03-T09)
    path("api/v1/", include("numo9.ops.urls")),  # console Operations pages (S-04-T12, S-05-T09)
    path("api/v1/", include("numo9.jobs.urls")),  # job tray: progress, events, retry (A-08-T06)
    path("api/v1/", include("numo9.audit.urls")),  # audit log and record history (A-04-T07)
    path("api/v1/", include("numo9.catalogue.urls")),  # products and feature keys (U-01-T09)
    path("api/v1/", include("numo9.packages.urls")),  # packages, prices, promo codes (U-02-T07)
    path("api/v1/", include("numo9.entitlements.urls")),  # entitlements bootstrap (U-03-T09)
    path("api/v1/", include("numo9.files.urls")),  # documents inbox and attachments (A-06)
    path("api/v1/", include("numo9.workspace.urls")),  # organisation directory (V-01)
    path("api/v1/", include("numo9.notifications.urls")),  # notification centre (A-07)
    path("api/v1/", include("numo9.orgsettings.urls")),  # organisation settings, locks (A-05)
    path("api/v1/", include("numo9.imports.urls")),  # imports and exports (B-03-T11)
    path("api/v1/", include("numo9.contacts.urls")),  # contacts (B-01-T11)
    path("api/v1/", include("numo9.items.urls")),  # items catalog (H-01-T10)
    path("api/v1/", include("numo9.inventory.urls")),  # stock: locations, levels (H-03-T08)
    path("api/v1/", include("numo9.ledger.urls")),  # journals read API (C-02-T15)
    path("api/v1/", include("numo9.conversion.urls")),  # conversion balances (C-05-T09)
    path("api/v1/", include("numo9.xero_import.urls")),  # Xero importer (T-01)
    path("api/v1/", include("numo9.banking.urls")),  # bank accounts and transactions (F-01-T07)
    path("api/v1/", include("numo9.purchases.urls")),  # bills (E-02)
    path("api/v1/", include("numo9.sales.urls")),  # invoices: email, PDF, view link (D-03a)
    # adjusted trial balance and proposed adjustments (K-10), before the report engine's routes
    path("api/v1/", include("numo9.adjustments.urls")),
    path("api/v1/", include("numo9.packs.urls")),  # management packs, engagement templates (K-06)
    path("api/v1/", include("numo9.reports.urls")),  # report engine: drill-down (K-01)
    path("api/v1/", include("numo9.assurance.urls")),  # exceptions engine (K-09)
    path("api/v1/", include("numo9.dashboard.urls")),  # organisation home (K-05)
    path("api/v1/", include("numo9.tax.urls")),  # tax codes and rates (G-01-T11)
    path("api/v1/", include("numo9.currencies.urls")),  # currencies and exchange rates (R-01)
    path("api/v1/", include("numo9.projects.urls")),  # projects (J-01)
    path("api/v1/", include("numo9.budgets.urls")),  # budgets (K-04)
    path("api/v1/", include("numo9.sheets.urls")),  # sheets — working papers (L-01)
    path("api/v1/", include("numo9.formulas.urls")),  # Formula Registry (H-11, ADR-0014)
    path("api/v1/", include("numo9.capture.urls")),  # receipt and bill capture (E-05)
    path("api/v1/", include("numo9.kpis.urls")),  # management KPIs (H-13)
    path("api/v1/", include("numo9.finance.urls")),  # loan register (FN-01)
    path("api/v1/", include("numo9.payroll.urls")),  # payroll constants (N-01)
    path("api/v1/", include("numo9.timesheets.urls")),  # timesheets (J-02)
    path("api/v1/", include("numo9.people.urls")),  # people — HR worker master (M-01)
    path("api/v1/", include("numo9.hrdocs.urls")),  # HR documents & letters (M-05)
    path("api/v1/", include("numo9.assets.urls")),  # fixed-asset register (I-01)
    path("api/v1/", include("numo9.timesheets.billing_urls")),  # billable items (J-03)
    path("api/v1/", include("numo9.assets.runs_urls")),  # depreciation runs (I-02)
    path("api/v1/", include("numo9.assets.disposal_urls")),  # disposals (I-05)
    path("api/v1/", include("numo9.assets.template_urls")),  # depreciation templates (I-04)
    path("api/v1/", include("numo9.assets.cca_urls")),  # CCA schedule and claim (I-03)
    path("api/v1/", include("numo9.corptax.urls")),  # corporate tax computation (G-08)
    path("api/v1/", include("numo9.eft.urls")),  # direct-deposit / EFT files (N-06)
    path("api/v1/", include("numo9.remittances.urls")),  # payroll remittances (N-07)
    path("api/v1/", include("numo9.taxproviders.urls")),  # tax-payment providers (P-06)
    path("api/v1/", include("numo9.taxpayments.urls")),  # tax payments (G-09)
    path("api/v1/", include("numo9.documents.urls")),  # document calculation (D-01-T09)
    path("api/v1/", include("numo9.billing.urls")),  # subscription billing (U-04)
    path("api/v1/", include("numo9.payments.urls")),  # online payments — Stripe Connect (P-01)
    # Invoice pay page (P-02-T11): public, under /api/v1/ so the proxy routes it like the API.
    path("api/v1/public/", include("numo9.payments.public_urls")),
    path("api/v1/", include("numo9.platform.urls")),  # platform console (U-06)
    path("api/v1/", include("numo9.uat.urls")),  # UAT sign-off sheet (T-02)
    path("api/v1/", include("numo9.bulk.urls")),  # bulk actions over organisations (V-03)
    path("api/v1/", include("numo9.staff.urls")),  # practice staff management (V-05)
    path("api/v1/", include("numo9.demo.urls")),  # demo organisations (U-07)
    path("api/v1/", include("numo9.training.urls")),  # training library (T-03-T15)
    path("api/v1/", include("numo9.golive.urls")),  # go-live cut-over checklist (T-05)
    path("api/v1/", include("numo9.founding.urls")),  # founding offer (U-08)
    path("api/v1/", include("numo9.leads.urls")),  # website leads in the console (Q-02)
    path("api/v1/", include("numo9.search.urls")),  # global search (A-09)
    path("api/v1/", include("numo9.scale.urls")),  # perf-only endpoints, off by default (S-06)
    path("api/v1/", include("numo9.leave.urls")),  # leave management (M-03)
    path("api/v1/", include("numo9.yearend.urls")),  # year-end slips (N-08)
    path("api/v1/", include("numo9.payroll.editions_urls")),  # CRA payroll tables (N-12-T13)
    path("api/v1/", include("numo9.roe.urls")),  # Records of Employment (N-09)
    path("api/v1/", include("numo9.holidays.urls")),  # stat holidays, run panel (N-13)
    path("api/v1/", include("numo9.people.me_urls")),  # employee self-service /o/<org>/me (M-06)
    # Public website API (Phase 4): the CMS content of the Numo9 website (Q-03-T07) — before the
    # public API v1, whose catch-all answers every other /api/public/v1/ path with problem+json.
    path("api/public/v1/", include("numo9.website_cms.public_urls")),
    # Public website API (Q-01): catalogue for the pricing page (Q-01-T06), cached 60 s.
    path("api/public/v1/", include("numo9.packages.public_urls")),
    # Public website API (Q-02-T03): lead capture — contact, demo, partner, newsletter forms.
    path("api/public/v1/", include("numo9.leads.public_urls")),
    path("api/v1/", include("numo9.public_api.settings_urls")),  # Settings › Developers (W-01)
    path("api/public/v1/", include("numo9.public_api.urls")),  # public API v1 (W-01)
    path("oauth/", include("numo9.public_api.oauth_urls")),  # OAuth 2.0 of the public API
    path("api/v1/", include("numo9.practice.urls")),  # practice management (O-01, O-02)
    path("api/v1/", include("numo9.deadlines.urls")),  # deadline calendar (O-04)
    path("api/v1/", include("numo9.portal.urls")),  # client portal (O-05)
    path("api/v1/", include("numo9.companion_apps.urls")),  # Numo9 apps (W-02, ADR-0022)
    path("api/v1/", include("numo9.support.urls")),  # Report a problem, support queue (T-05H)
    path("api/v1/", include("numo9.mobile.urls")),  # native app: devices, config (Y-01)
    # Mobile app support (Phase 7, Y-02/Y-03): organisation from the X-Numo9-Org header.
    path("api/v1/", include("numo9.mobile_home.urls")),  # home, needs-you (Y-02-T03, T04)
    path("api/v1/", include("numo9.files.upload_session_urls")),  # resumable uploads (Y-02-T32)
    path("api/v1/", include("numo9.people.mobile_me_urls")),  # me/employee/* (Y-03-T03)
    # Sign-up, email verification, login, logout, password reset (A-02): django-allauth headless,
    # browser client only (/_allauth/browser/v1/…). OpenAPI: /_allauth/openapi.html in dev.
    path("_allauth/", include("numo9.accounts.urls")),
    # Email provider delivery webhooks (A-07-T08): django-anymail's tracking views,
    # /webhooks/email/<provider>/tracking/, HTTP basic auth with ANYMAIL_WEBHOOK_SECRET.
    path("webhooks/email/", include("anymail.urls")),
    # Stripe billing webhooks (U-04-T06): signed by Stripe, stored once, processed by Celery.
    path("webhooks/stripe/", stripe_webhook, name="stripe-webhook"),
    # Stripe Connect webhooks (P-01-T06): connected accounts' events, own signing secret.
    path("webhooks/stripe/connect/", connect_webhook, name="stripe-connect-webhook"),
]
