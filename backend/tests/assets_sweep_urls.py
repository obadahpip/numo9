"""URLconf of the fixed-asset routes alone, for a fast tenant sweep (I-01-T14)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.assets.urls"))]
