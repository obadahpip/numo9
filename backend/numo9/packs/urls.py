"""Management packs and engagement templates routes (K-06-T08), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"
PACKS = f"{ORG}reports/packs"
TEMPLATES = f"{ORG}reports/engagement-templates"

urlpatterns = [
    path(PACKS, api.PackListView.as_view(), name="packs"),
    path(f"{PACKS}/sections", api.PackSectionsView.as_view(), name="pack-sections"),
    path(f"{PACKS}/runs/<uuid:public_id>", api.PackRunDetailView.as_view(), name="pack-run"),
    path(
        f"{PACKS}/runs/<uuid:public_id>/file", api.PackRunFileView.as_view(), name="pack-run-file"
    ),
    path(
        f"{PACKS}/runs/<uuid:public_id>/publish",
        api.PackRunPublishView.as_view(),
        name="pack-run-publish",
    ),
    path(f"{PACKS}/<uuid:public_id>", api.PackDetailView.as_view(), name="pack"),
    path(f"{PACKS}/<uuid:public_id>/runs", api.PackRunsView.as_view(), name="pack-runs"),
    path(TEMPLATES, api.TemplateListView.as_view(), name="engagement-templates"),
    path(
        f"{TEMPLATES}/placeholders",
        api.TemplatePlaceholdersView.as_view(),
        name="engagement-template-placeholders",
    ),
    path(
        f"{TEMPLATES}/<uuid:public_id>",
        api.TemplateDetailView.as_view(),
        name="engagement-template",
    ),
    path(
        f"{TEMPLATES}/<uuid:public_id>/publish",
        api.TemplatePublishView.as_view(),
        name="engagement-template-publish",
    ),
    path(
        f"{TEMPLATES}/<uuid:public_id>/preview",
        api.TemplatePreviewView.as_view(),
        name="engagement-template-preview",
    ),
]
