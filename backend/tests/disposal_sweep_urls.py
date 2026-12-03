"""URLconf of the disposal routes alone, for a fast tenant sweep (I-05-T09)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.assets.disposal_urls"))]
