"""Disposal routes, under /api/v1/ (I-05-T09): ``o/<org>/assets/<id>/dispose…``,
``o/<org>/assets/disposals…`` and ``o/<org>/assets/disposal-proceeds`` (``disposal_api``). Included
from ``numo9.urls`` beside the register's ``numo9.assets.urls``: the fixed paths never match the
register's ``assets/<uuid>`` route."""

from django.urls import path

from . import disposal_api

ORG = "o/<uuid:org>/"
ASSETS = f"{ORG}assets"
DISPOSALS = f"{ASSETS}/disposals"

urlpatterns = [
    path(DISPOSALS, disposal_api.DisposalListView.as_view(), name="assets-disposals"),
    path(
        f"{ASSETS}/disposal-proceeds",
        disposal_api.DisposalProceedsView.as_view(),
        name="assets-disposal-proceeds",
    ),
    path(
        f"{DISPOSALS}/<uuid:public_id>",
        disposal_api.DisposalDetailView.as_view(),
        name="assets-disposal",
    ),
    path(
        f"{DISPOSALS}/<uuid:public_id>/reverse",
        disposal_api.DisposalReverseView.as_view(),
        name="assets-disposal-reverse",
    ),
    path(
        f"{ASSETS}/<uuid:public_id>/dispose/preview",
        disposal_api.DisposePreviewView.as_view(),
        name="asset-dispose-preview",
    ),
    path(
        f"{ASSETS}/<uuid:public_id>/dispose",
        disposal_api.DisposeView.as_view(),
        name="asset-dispose",
    ),
]
