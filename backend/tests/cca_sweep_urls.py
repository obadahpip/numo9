"""URLconf of the CCA claim routes alone, for a fast tenant sweep (I-03-T19)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.assets.cca_urls"))]
