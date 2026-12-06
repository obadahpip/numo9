"""URLconf of the leave routes alone, for a fast tenant sweep (M-03-T10)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.leave.urls"))]
