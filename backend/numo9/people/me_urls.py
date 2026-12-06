"""Employee self-service routes (M-06-T03), under /api/v1/o/<org>/me/ (``numo9.people.me_api``)."""

from django.urls import path

from . import me_api as api
from . import self_service_api

ME = "o/<uuid:org>/me"
STUB = f"{ME}/pay-stubs/<uuid:public_id>"

urlpatterns = [
    path(ME, api.MeView.as_view(), name="me"),
    path(f"{ME}/pay-stubs", api.PayStubListView.as_view(), name="me-pay-stubs"),
    path(STUB, api.PayStubDetailView.as_view(), name="me-pay-stub"),
    path(f"{STUB}/pdf", api.PayStubPdfView.as_view(), name="me-pay-stub-pdf"),
    path(f"{ME}/slips", api.SlipListView.as_view(), name="me-slips"),
    path(f"{ME}/slips/<uuid:public_id>", api.SlipDetailView.as_view(), name="me-slip"),
    path(f"{ME}/slips/<uuid:public_id>/pdf", api.SlipPdfView.as_view(), name="me-slip-pdf"),
    path(f"{ME}/leave", api.LeaveView.as_view(), name="me-leave"),
    path(f"{ME}/leave/preview", api.LeavePreviewView.as_view(), name="me-leave-preview"),
    path(f"{ME}/leave/requests", api.LeaveRequestListView.as_view(), name="me-leave-requests"),
    path(
        f"{ME}/leave/requests/<uuid:public_id>",
        api.LeaveRequestDetailView.as_view(),
        name="me-leave-request",
    ),
    path(
        f"{ME}/leave/requests/<uuid:public_id>/cancel",
        api.LeaveRequestCancelView.as_view(),
        name="me-leave-request-cancel",
    ),
    path(f"{ME}/claims", api.ClaimListView.as_view(), name="me-claims"),
    path(f"{ME}/claims/<uuid:public_id>", api.ClaimDetailView.as_view(), name="me-claim"),
    path(
        f"{ME}/claims/<uuid:public_id>/submit",
        api.ClaimSubmitView.as_view(),
        name="me-claim-submit",
    ),
    path(f"{ME}/timesheets", api.TimesheetListView.as_view(), name="me-timesheets"),
    path(f"{ME}/timesheets/submit", api.TimesheetSubmitView.as_view(), name="me-timesheets-submit"),
    path(
        f"{ME}/timesheets/<uuid:public_id>",
        api.TimesheetDetailView.as_view(),
        name="me-timesheet",
    ),
    path(f"{ME}/profile", api.ProfileView.as_view(), name="me-profile"),
    path(f"{ME}/tour", self_service_api.TourView.as_view(), name="me-tour"),
    path(f"{ME}/profile/changes", api.ProfileChangeListView.as_view(), name="me-profile-changes"),
    path(f"{ME}/uploads", api.UploadView.as_view(), name="me-uploads"),
    path(
        f"{ME}/uploads/<uuid:public_id>/finalize",
        api.UploadFinalizeView.as_view(),
        name="me-upload-finalize",
    ),
]
