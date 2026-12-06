"""Year-end routes, under /api/v1/: transmitter settings (N-08-T04), T5 worksheet (N-08-T11)."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/payroll/year-end/"

urlpatterns = [
    path(f"{ORG}transmitter", api.TransmitterView.as_view(), name="yearend-transmitter"),
    path(f"{ORG}t5/accounts", api.T5AccountsView.as_view(), name="yearend-t5-accounts"),
    path(
        f"{ORG}t5/accounts/<uuid:public_id>",
        api.T5AccountView.as_view(),
        name="yearend-t5-account",
    ),
    path(f"{ORG}t5/recipients", api.T5RecipientsView.as_view(), name="yearend-t5-recipients"),
    path(
        f"{ORG}t5/recipients/<uuid:public_id>",
        api.T5RecipientView.as_view(),
        name="yearend-t5-recipient",
    ),
    path(
        f"{ORG}<int:year>/t5/worksheet",
        api.T5WorksheetView.as_view(),
        name="yearend-t5-worksheet",
    ),
    path(
        f"{ORG}<int:year>/t5/worksheet/refresh",
        api.T5RefreshView.as_view(),
        name="yearend-t5-refresh",
    ),
    path(f"{ORG}<int:year>/t5/payments", api.T5PaymentsView.as_view(), name="yearend-t5-payments"),
    path(
        f"{ORG}<int:year>/t5/payments/<uuid:public_id>",
        api.T5PaymentView.as_view(),
        name="yearend-t5-payment",
    ),
]
