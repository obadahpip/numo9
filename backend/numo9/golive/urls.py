"""Go-live routes (T-05), mounted under /api/v1/."""

from django.urls import path

from . import api, parallel_api

urlpatterns = [
    path(
        "platform/parallel-run/gst",
        parallel_api.GstParallelRunView.as_view(),
        name="platform-parallel-run-gst",
    ),
    path(
        "platform/parallel-run/payroll",
        parallel_api.PayrollParallelRunView.as_view(),
        name="platform-parallel-run-payroll",
    ),
    path("platform/cutover", api.ChecklistView.as_view(), name="platform-cutover"),
    path("platform/cutover/<str:key>", api.StepView.as_view(), name="platform-cutover-step"),
    path(
        "platform/cutover/<str:key>/<str:action>",
        api.StepActionView.as_view(),
        name="platform-cutover-step-action",
    ),
]
