"""URLconf of the companion-app routes alone, for a fast tenant sweep (W-02)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.companion_apps.urls"))]
