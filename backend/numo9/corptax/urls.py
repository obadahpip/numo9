"""Corporate tax routes, under /api/v1/ (G-08-T14): ``o/<org>/tax/corporate/…`` (``api``), and
the tax-purpose statements ``o/<org>/reports/tax-statements/{is,bs}`` (K-08, ``statements_api``).
Included from ``numo9.urls`` beside the tax engine's and the CCA claim's routes; the tax year is a
number, so ``tax/corporate/profile`` never meets it."""

from django.urls import path

from . import api, rates_api, statements_api

BASE = "o/<uuid:org>/tax/corporate"
YEAR = f"{BASE}/<int:tax_year>"

urlpatterns = [
    # K-08: the tax-purpose statements, beside the other reports.
    path(
        "o/<uuid:org>/reports/tax-statements/is",
        statements_api.TaxStatementView.as_view(),
        {"kind": "is"},
        name="report-tax-income-statement",
    ),
    path(
        "o/<uuid:org>/reports/tax-statements/is/export",
        statements_api.TaxStatementExportView.as_view(),
        {"kind": "is"},
        name="report-tax-income-statement-export",
    ),
    path(
        "o/<uuid:org>/reports/tax-statements/bs/export",
        statements_api.TaxStatementExportView.as_view(),
        {"kind": "bs"},
        name="report-tax-balance-sheet-export",
    ),
    path(
        "o/<uuid:org>/reports/tax-statements/bs",
        statements_api.TaxStatementView.as_view(),
        {"kind": "bs"},
        name="report-tax-balance-sheet",
    ),
    path(f"{BASE}/profile", api.ProfileView.as_view(), name="tax-corporate-profile"),
    path(f"{BASE}/rates", rates_api.OrgRatesView.as_view(), name="tax-corporate-rates"),
    path(
        f"{BASE}/rates/proposals",
        rates_api.OrgProposalView.as_view(),
        name="tax-corporate-rate-propose",
    ),
    # Platform console (G-08-T17): the rates are platform data.
    path(
        "platform/tax/corporate-rates",
        rates_api.PlatformRatesView.as_view(),
        name="platform-corporate-rates",
    ),
    path(
        "platform/tax/corporate-rates/<int:pk>/confirm",
        rates_api.PlatformRateConfirmView.as_view(),
        name="platform-corporate-rate-confirm",
    ),
    path(
        "platform/tax/corporate-rate-proposals",
        rates_api.PlatformProposalsView.as_view(),
        name="platform-corporate-rate-proposals",
    ),
    path(
        "platform/tax/corporate-rate-proposals/<uuid:public_id>/decide",
        rates_api.PlatformProposalDecideView.as_view(),
        name="platform-corporate-rate-proposal-decide",
    ),
    path(YEAR, api.ComputationView.as_view(), name="tax-corporate-computation"),
    path(f"{YEAR}/compute", api.ComputeView.as_view(), name="tax-corporate-compute"),
    path(f"{YEAR}/confirm", api.ConfirmView.as_view(), name="tax-corporate-confirm"),
    path(f"{YEAR}/versions", api.VersionsView.as_view(), name="tax-corporate-versions"),
    path(f"{YEAR}/versions/<int:number>", api.VersionView.as_view(), name="tax-corporate-version"),
    path(f"{YEAR}/diff", api.DiffView.as_view(), name="tax-corporate-diff"),
    path(f"{YEAR}/preview", api.PreviewView.as_view(), name="tax-corporate-preview"),
    path(f"{YEAR}/payments", api.PaymentsView.as_view(), name="tax-corporate-payments"),
    path(
        f"{YEAR}/payments/<uuid:public_id>",
        api.PaymentView.as_view(),
        name="tax-corporate-payment",
    ),
]
