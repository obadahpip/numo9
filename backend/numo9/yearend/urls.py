"""Year-end routes, under /api/v1/: transmitter settings (N-08-T04)."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/payroll/year-end/"

urlpatterns = [
    path(f"{ORG}transmitter", api.TransmitterView.as_view(), name="yearend-transmitter"),
]
