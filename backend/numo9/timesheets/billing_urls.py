"""Billable items routes (J-03-T07), under /api/v1/."""

from django.urls import path

from . import billing_api

ORG = "o/<uuid:org>/"

urlpatterns = [
    path(
        f"{ORG}invoices/<uuid:public_id>/billable-items",
        billing_api.BillableItemsView.as_view(),
        name="invoice-billable-items",
    ),
    path(
        f"{ORG}projects/<uuid:public_id>/unbilled",
        billing_api.ProjectUnbilledView.as_view(),
        name="project-unbilled",
    ),
]
