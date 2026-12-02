"""URLconf of the billable items routes alone, for a fast tenant sweep (J-03-T07)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.timesheets.billing_urls"))]
