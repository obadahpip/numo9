"""URLconf of the timesheets routes alone, for a fast tenant sweep (J-02-T07)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.timesheets.urls"))]
