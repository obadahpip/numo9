"""HR documents routes (M-05), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/hr-documents/"

urlpatterns = [
    path(f"{ORG}templates", api.TemplateListView.as_view(), name="hrdocs-templates"),
    path(f"{ORG}templates/preview", api.PreviewView.as_view(), name="hrdocs-templates-preview"),
    path(
        f"{ORG}templates/<uuid:public_id>",
        api.TemplateDetailView.as_view(),
        name="hrdocs-template",
    ),
    path(
        f"{ORG}templates/<uuid:public_id>/restore",
        api.TemplateRestoreView.as_view(),
        name="hrdocs-template-restore",
    ),
    path(f"{ORG}fields", api.FieldListView.as_view(), name="hrdocs-fields"),
    path(f"{ORG}letters", api.LetterListView.as_view(), name="hrdocs-letters"),
    path(f"{ORG}letters/check", api.LetterCheckView.as_view(), name="hrdocs-letters-check"),
    path(f"{ORG}letters/<uuid:public_id>", api.LetterDetailView.as_view(), name="hrdocs-letter"),
]
