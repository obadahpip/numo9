"""Projects routes (J-01-T07), under /api/v1/."""

from django.urls import path

from . import api

ORG = "o/<uuid:org>/"
PROJECT = f"{ORG}projects/<uuid:public_id>"
TASKS = f"{ORG}projects/<uuid:project_public_id>/tasks"

urlpatterns = [
    path(f"{ORG}projects", api.ProjectListView.as_view(), name="projects"),
    path(PROJECT, api.ProjectDetailView.as_view(), name="project"),
    path(f"{PROJECT}/pnl", api.ProjectPnlView.as_view(), name="project-pnl"),
    path(f"{PROJECT}/lines", api.ProjectLinesView.as_view(), name="project-lines"),
    path(TASKS, api.TaskListView.as_view(), name="project-tasks"),
    path(f"{TASKS}/<uuid:public_id>", api.TaskDetailView.as_view(), name="project-task"),
]
