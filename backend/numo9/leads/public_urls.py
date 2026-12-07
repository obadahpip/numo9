"""Public lead endpoint (Q-02-T03), mounted at /api/public/v1/."""

from django.urls import path

from . import public

urlpatterns = [
    path("leads/", public.LeadSubmitView.as_view(), name="public-leads"),
]
