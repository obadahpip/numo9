"""Items routes (H-01-T10…T13), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/inventory/"

urlpatterns = [
    path(f"{ORG}items", api.ItemListView.as_view(), name="inventory-items"),
    path(
        f"{ORG}items/account-preview",
        api.ItemAccountPreviewView.as_view(),
        name="inventory-items-account-preview",
    ),
    path(f"{ORG}items/<uuid:public_id>", api.ItemDetailView.as_view(), name="inventory-item"),
    path(
        f"{ORG}items/<uuid:public_id>/archive",
        api.ItemArchiveView.as_view(),
        name="inventory-item-archive",
    ),
    path(
        f"{ORG}items/<uuid:public_id>/restore",
        api.ItemRestoreView.as_view(),
        name="inventory-item-restore",
    ),
]
