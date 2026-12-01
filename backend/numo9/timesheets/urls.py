"""Timesheets routes (J-02-T07), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"
ENTRIES = f"{ORG}time-entries"

urlpatterns = [
    path(ENTRIES, api.TimeEntryListView.as_view(), name="time-entries"),
    path(f"{ENTRIES}/cell", api.TimeEntryCellView.as_view(), name="time-entries-cell"),
    path(f"{ENTRIES}/options", api.TimeEntryOptionsView.as_view(), name="time-entries-options"),
    path(f"{ENTRIES}/submit", api.TimeEntrySubmitView.as_view(), name="time-entries-submit"),
    path(f"{ENTRIES}/approve", api.TimeEntryApproveView.as_view(), name="time-entries-approve"),
    path(f"{ENTRIES}/reject", api.TimeEntryRejectView.as_view(), name="time-entries-reject"),
    path(
        f"{ENTRIES}/unapprove",
        api.TimeEntryUnapproveView.as_view(),
        name="time-entries-unapprove",
    ),
    path(f"{ENTRIES}/<uuid:public_id>", api.TimeEntryDetailView.as_view(), name="time-entry"),
    path(f"{ORG}timer", api.TimerView.as_view(), name="timer"),
    path(f"{ORG}timer/start", api.TimerStartView.as_view(), name="timer-start"),
    path(f"{ORG}timer/stop", api.TimerStopView.as_view(), name="timer-stop"),
    path(f"{ORG}time-rates", api.TimeRateListView.as_view(), name="time-rates"),
    path(
        f"{ORG}time-rates/<uuid:user_public_id>",
        api.TimeRateDetailView.as_view(),
        name="time-rate",
    ),
]
