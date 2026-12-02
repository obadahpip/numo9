"""Depreciation template routes, under /api/v1/ (I-04-T08): ``o/<org>/assets/templates…``
(``template_api``). Included from ``numo9.urls`` beside the register's ``numo9.assets.urls``: the
fixed path ``templates`` never matches the register's ``assets/<uuid>`` route."""

from django.urls import path

from . import template_api

ORG = "o/<uuid:org>/"
TEMPLATES = f"{ORG}assets/templates"
VERSION = f"{TEMPLATES}/<uuid:public_id>"

urlpatterns = [
    path(TEMPLATES, template_api.TemplateListView.as_view(), name="assets-templates"),
    path(
        f"{TEMPLATES}/validate",
        template_api.TemplateValidateView.as_view(),
        name="assets-templates-validate",
    ),
    path(
        f"{TEMPLATES}/validate/errors.xlsx",
        template_api.TemplateErrorsView.as_view(),
        name="assets-templates-errors",
    ),
    path(VERSION, template_api.TemplateDetailView.as_view(), name="assets-template"),
    path(
        f"{VERSION}/publish",
        template_api.TemplatePublishView.as_view(),
        name="assets-template-publish",
    ),
    path(
        f"{VERSION}/compare",
        template_api.TemplateCompareView.as_view(),
        name="assets-template-compare",
    ),
    path(
        f"{VERSION}/apply-preview",
        template_api.TemplateApplyPreviewView.as_view(),
        name="assets-template-apply-preview",
    ),
    path(
        f"{VERSION}/apply", template_api.TemplateApplyView.as_view(), name="assets-template-apply"
    ),
]
