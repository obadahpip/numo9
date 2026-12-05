"""Corporate tax routes, under /api/v1/ (G-08-T14): ``o/<org>/tax/corporate/…`` (``api``).
Included from ``numo9.urls`` beside the tax engine's and the CCA claim's routes; the tax year is a
number, so ``tax/corporate/profile`` never meets it."""

from django.urls import path

from . import api

BASE = "o/<uuid:org>/tax/corporate"
YEAR = f"{BASE}/<int:tax_year>"

urlpatterns = [
    path(f"{BASE}/profile", api.ProfileView.as_view(), name="tax-corporate-profile"),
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
