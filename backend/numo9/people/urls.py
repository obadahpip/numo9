"""People (HR) routes (M-01), under /api/v1/."""

from django.urls import path

from . import reveal_api

ORG = "o/<uuid:org>/"
WORKER = f"{ORG}people/workers/<uuid:public_id>"

urlpatterns = [
    path(
        f"{WORKER}/reveal-sin", reveal_api.RevealSinView.as_view(), name="people-worker-reveal-sin"
    ),
    path(
        f"{WORKER}/reveal-bank",
        reveal_api.RevealBankView.as_view(),
        name="people-worker-reveal-bank",
    ),
]
