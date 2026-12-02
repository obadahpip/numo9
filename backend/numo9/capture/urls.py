"""Capture routes (E-05-T14), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/capture/"

urlpatterns = [
    path(f"{ORG}items", api.CaptureItemListView.as_view(), name="capture-items"),
    path(
        f"{ORG}items/bulk-confirm",
        api.CaptureBulkConfirmView.as_view(),
        name="capture-items-bulk-confirm",
    ),
    path(f"{ORG}items/<uuid:public_id>", api.CaptureItemDetailView.as_view(), name="capture-item"),
    path(
        f"{ORG}items/<uuid:public_id>/confirm",
        api.CaptureItemConfirmView.as_view(),
        name="capture-item-confirm",
    ),
    path(
        f"{ORG}items/<uuid:public_id>/pages/<int:number>",
        api.CaptureItemPageView.as_view(),
        name="capture-item-page",
    ),
    path(
        f"{ORG}items/<uuid:public_id>/dismiss",
        api.CaptureItemDismissView.as_view(),
        name="capture-item-dismiss",
    ),
    path(
        f"{ORG}items/<uuid:public_id>/retry",
        api.CaptureItemRetryView.as_view(),
        name="capture-item-retry",
    ),
]
