"""HR documents routes (M-05), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/hr-documents/"

urlpatterns = [
    path(f"{ORG}letters", api.LetterListView.as_view(), name="hrdocs-letters"),
    path(f"{ORG}letters/check", api.LetterCheckView.as_view(), name="hrdocs-letters-check"),
    path(f"{ORG}letters/<uuid:public_id>", api.LetterDetailView.as_view(), name="hrdocs-letter"),
]
