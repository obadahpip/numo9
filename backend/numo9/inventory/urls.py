"""Stock routes, under /api/v1/: locations, stock levels and stock cards (H-03-T08)."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/inventory/"
LOCATION = f"{ORG}locations/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}locations", api.LocationListView.as_view(), name="inventory-locations"),
    path(LOCATION, api.LocationDetailView.as_view(), name="inventory-location"),
    path(
        f"{LOCATION}/archive", api.LocationArchiveView.as_view(), name="inventory-location-archive"
    ),
    path(
        f"{LOCATION}/restore", api.LocationRestoreView.as_view(), name="inventory-location-restore"
    ),
    path(
        f"{LOCATION}/make-default",
        api.LocationMakeDefaultView.as_view(),
        name="inventory-location-make-default",
    ),
    path(f"{ORG}stock-levels", api.StockLevelListView.as_view(), name="inventory-stock-levels"),
    path(
        f"{ORG}items/<uuid:public_id>/stock-card",
        api.StockCardView.as_view(),
        name="inventory-item-stock-card",
    ),
    path(
        f"{ORG}credit-notes/<uuid:public_id>/returns",
        api.CreditNoteReturnsView.as_view(),
        name="inventory-credit-note-returns",
    ),
]
