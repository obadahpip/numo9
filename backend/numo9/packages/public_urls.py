"""Public website API routes of the packages app (Q-01-T06), under /api/public/v1/."""

from django.urls import path

from . import catalogue_public

urlpatterns = [
    # Public catalogue for the website (Q-01-T06): anyone, cached 60 s.
    path("catalogue/", catalogue_public.PublicCatalogueView.as_view(), name="public-catalogue"),
]
