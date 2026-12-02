"""URLconf of the budgets routes alone, for a fast tenant sweep (K-04-T05)."""

from django.urls import include, path

urlpatterns = [path("api/v1/", include("numo9.budgets.urls"))]
