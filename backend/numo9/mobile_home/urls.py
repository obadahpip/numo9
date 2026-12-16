"""Mobile owner routes (Y-02-T03, Y-02-T04), under /api/v1/ — organisation from X-Numo9-Org."""

from django.urls import path

from . import api

urlpatterns = [
    path("mobile/home", api.MobileHomeView.as_view(), name="mobile-home"),
    path("mobile/needs-you", api.MobileNeedsYouView.as_view(), name="mobile-needs-you"),
]
