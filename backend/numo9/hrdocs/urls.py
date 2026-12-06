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
    path(f"{ORG}policies", api.PolicyListView.as_view(), name="hrdocs-policies"),
    path(f"{ORG}policies/<uuid:public_id>", api.PolicyDetailView.as_view(), name="hrdocs-policy"),
    path(
        f"{ORG}policies/<uuid:public_id>/versions",
        api.PolicyVersionsView.as_view(),
        name="hrdocs-policy-versions",
    ),
    path(
        f"{ORG}policies/<uuid:public_id>/remind",
        api.PolicyRemindView.as_view(),
        name="hrdocs-policy-remind",
    ),
    path(
        f"{ORG}policy-versions/<uuid:public_id>",
        api.PolicyVersionDetailView.as_view(),
        name="hrdocs-policy-version",
    ),
    path(
        f"{ORG}policy-versions/<uuid:public_id>/publish",
        api.PolicyPublishView.as_view(),
        name="hrdocs-policy-publish",
    ),
]
