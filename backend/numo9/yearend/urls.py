"""Year-end routes, under /api/v1/: transmitter settings (N-08-T04), T5 worksheet (N-08-T11), the
year-end hub (N-08-T20)."""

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
    path(f"{ORG}<int:year>", api.YearOverviewView.as_view(), name="yearend-year"),
    path(f"{ORG}<int:year>/build", api.YearBuildView.as_view(), name="yearend-build"),
    path(f"{ORG}<int:year>/slips", api.YearSlipsView.as_view(), name="yearend-slips"),
    path(f"{ORG}<int:year>/slips.pdf", api.YearSlipsPdfView.as_view(), name="yearend-slips-pdf"),
    path(
        f"{ORG}<int:year>/slips/<uuid:public_id>",
        api.YearSlipView.as_view(),
        name="yearend-slip",
    ),
    path(
        f"{ORG}<int:year>/slips/<uuid:public_id>/cancel",
        api.YearSlipCancelView.as_view(),
        name="yearend-slip-cancel",
    ),
    path(
        f"{ORG}<int:year>/slips/<uuid:public_id>/pdf",
        api.YearSlipPdfView.as_view(),
        name="yearend-slip-pdf",
    ),
    path(
        f"{ORG}<int:year>/review",
        api.YearTransitionView.as_view(action="review"),
        name="yearend-review",
    ),
    path(
        f"{ORG}<int:year>/reopen",
        api.YearTransitionView.as_view(action="reopen"),
        name="yearend-reopen",
    ),
    path(
        f"{ORG}<int:year>/generate",
        api.YearTransitionView.as_view(action="generate"),
        name="yearend-generate",
    ),
    path(f"{ORG}<int:year>/issue", api.YearIssueView.as_view(), name="yearend-issue"),
    path(f"{ORG}<int:year>/filings", api.YearFilingsView.as_view(), name="yearend-filings"),
    path(
        f"{ORG}<int:year>/filings/<uuid:public_id>",
        api.YearFilingView.as_view(),
        name="yearend-filing",
    ),
    path(
        f"{ORG}<int:year>/filings/<uuid:public_id>/xml",
        api.YearFilingXmlView.as_view(),
        name="yearend-filing-xml",
    ),
    path(
        f"{ORG}<int:year>/filings/<uuid:public_id>/validate",
        api.YearFilingValidateView.as_view(),
        name="yearend-filing-validate",
    ),
    path(
        f"{ORG}<int:year>/amendments", api.YearAmendmentsView.as_view(), name="yearend-amendments"
    ),
    path(f"{ORG}<int:year>/rl1", api.YearRL1View.as_view(), name="yearend-rl1"),
    path(f"{ORG}<int:year>/t4/review", api.YearT4ReviewView.as_view(), name="yearend-t4-review"),
    path(f"{ORG}<int:year>/rl1.csv", api.YearRL1CsvView.as_view(), name="yearend-rl1-csv"),
]
