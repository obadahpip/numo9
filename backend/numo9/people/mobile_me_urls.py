"""Employee self-service for the mobile app (Y-03-T03), under /api/v1/me/employee/ — the
organisation from the X-Numo9-Org header (``numo9.people.mobile_me_api``)."""

from typing import Any

from django.urls import path

from . import mobile_me_api as api

ME = "me/employee"
STUB = f"{ME}/pay-stubs/<uuid:public_id>"
SLIP = f"{ME}/slips/<uuid:public_id>"
LEAVE = f"{ME}/leave/requests/<uuid:public_id>"
CLAIM = f"{ME}/claims/<uuid:public_id>"
#: The M-06 handlers take the URL's organisation; here it comes from the header.
NO_ORG: dict[str, Any] = {"org": None}

urlpatterns = [
    path(ME, api.Me.as_view(), NO_ORG, name="mobile-me"),
    path(f"{ME}/pay-stubs", api.PayStubList.as_view(), NO_ORG, name="mobile-me-pay-stubs"),
    path(STUB, api.PayStubDetail.as_view(), NO_ORG, name="mobile-me-pay-stub"),
    path(f"{STUB}/pdf", api.PayStubPdf.as_view(), NO_ORG, name="mobile-me-pay-stub-pdf"),
    path(f"{ME}/slips", api.SlipListView.as_view(), NO_ORG, name="mobile-me-slips"),
    path(SLIP, api.SlipDetailView.as_view(), NO_ORG, name="mobile-me-slip"),
    path(f"{SLIP}/pdf", api.SlipPdf.as_view(), NO_ORG, name="mobile-me-slip-pdf"),
    path(f"{ME}/leave", api.Leave.as_view(), NO_ORG, name="mobile-me-leave"),
    path(f"{ME}/leave/preview", api.LeavePreview.as_view(), NO_ORG, name="mobile-me-leave-preview"),
    path(
        f"{ME}/leave/requests", api.LeaveRequests.as_view(), NO_ORG, name="mobile-me-leave-requests"
    ),
    path(LEAVE, api.LeaveRequest.as_view(), NO_ORG, name="mobile-me-leave-request"),
    path(
        f"{LEAVE}/cancel",
        api.LeaveRequestCancel.as_view(),
        NO_ORG,
        name="mobile-me-leave-request-cancel",
    ),
    path(f"{ME}/claims", api.Claims.as_view(), NO_ORG, name="mobile-me-claims"),
    path(
        f"{ME}/claims/mileage-rate",
        api.ClaimMileageRate.as_view(),
        NO_ORG,
        name="mobile-me-claims-mileage-rate",
    ),
    path(CLAIM, api.Claim.as_view(), NO_ORG, name="mobile-me-claim"),
    path(f"{CLAIM}/submit", api.ClaimSubmit.as_view(), NO_ORG, name="mobile-me-claim-submit"),
    path(f"{CLAIM}/resubmit", api.ClaimResubmit.as_view(), NO_ORG, name="mobile-me-claim-resubmit"),
    path(f"{ME}/timesheets", api.Timesheets.as_view(), NO_ORG, name="mobile-me-timesheets"),
    path(
        f"{ME}/timesheets/submit",
        api.TimesheetSubmit.as_view(),
        NO_ORG,
        name="mobile-me-timesheets-submit",
    ),
    path(
        f"{ME}/timesheets/<uuid:public_id>",
        api.Timesheet.as_view(),
        NO_ORG,
        name="mobile-me-timesheet",
    ),
    path(f"{ME}/profile", api.ProfileView.as_view(), NO_ORG, name="mobile-me-profile"),
]
