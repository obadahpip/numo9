
"""Mobile owner routes (Y-02-T03, T04, T24…T27, T38), under /api/v1/ — organisation from X-Numo9-Org."""

from django.urls import path

from . import api

urlpatterns = [
    path("mobile/home", api.MobileHomeView.as_view(), name="mobile-home"),
    path("mobile/needs-you", api.MobileNeedsYouView.as_view(), name="mobile-needs-you"),
    path("mobile/loans", api.MobileLoansView.as_view(), name="mobile-loans"),

    path("mobile/approvals", api.MobileApprovalsView.as_view(), name="mobile-approvals"),
    path(
        "mobile/approvals/bills/<uuid:public_id>",
        api.MobileBillApprovalView.as_view(),
        name="mobile-bill-approval",
    ),
]
