"""People (HR) routes (M-01), under /api/v1/."""

from django.urls import path

from . import api, classification_api, onboarding_api, reveal_api, self_service_api, structure_api

ORG = "o/<uuid:org>/"
WORKER = f"{ORG}people/workers/<uuid:public_id>"

DEPARTMENT = f"{ORG}people/departments/<uuid:public_id>"
POSITION = f"{ORG}people/positions/<uuid:public_id>"
ASSIGNMENT = f"{ORG}people/assignments/<uuid:public_id>"
S = structure_api
C = classification_api
CLASSIFICATIONS = f"{ORG}people/classifications"
ASSESSMENT = f"{CLASSIFICATIONS}/<uuid:public_id>"
B = onboarding_api
CHECKLIST = f"{ORG}people/checklists/<uuid:public_id>"
TD1 = f"{ORG}people/td1/<uuid:public_id>"
DEPOSIT = f"{ORG}people/direct-deposit/<uuid:public_id>"

urlpatterns = [
    # Structure (M-02-T08).
    path(f"{ORG}people/departments", S.DepartmentListView.as_view(), name="people-departments"),
    path(DEPARTMENT, S.DepartmentDetailView.as_view(), name="people-department"),
    path(
        f"{DEPARTMENT}/restore",
        S.DepartmentRestoreView.as_view(),
        name="people-department-restore",
    ),
    path(f"{ORG}people/positions", S.PositionListView.as_view(), name="people-positions"),
    path(POSITION, S.PositionDetailView.as_view(), name="people-position"),
    path(f"{ORG}people/assignments", S.AssignmentListView.as_view(), name="people-assignments"),
    path(ASSIGNMENT, S.AssignmentDetailView.as_view(), name="people-assignment"),
    path(f"{ORG}people/org-chart", S.OrgChartView.as_view(), name="people-org-chart"),
    # Workers (M-01).
    path(f"{ORG}people/workers", api.WorkerListView.as_view(), name="people-workers"),
    path(f"{ORG}people/workers/export", api.WorkerExportView.as_view(), name="people-export"),
    path(f"{ORG}people/workers/import", api.WorkerImportView.as_view(), name="people-import"),
    path(WORKER, api.WorkerDetailView.as_view(), name="people-worker"),
    path(f"{WORKER}/status", api.WorkerStatusView.as_view(), name="people-worker-status"),
    path(
        f"{WORKER}/reveal-sin", reveal_api.RevealSinView.as_view(), name="people-worker-reveal-sin"
    ),
    path(
        f"{ORG}people/profile-changes",
        self_service_api.ProfileChangeListView.as_view(),
        name="people-profile-changes",
    ),
    path(
        f"{ORG}people/profile-changes/<uuid:public_id>/decision",
        self_service_api.ProfileChangeDecisionView.as_view(),
        name="people-profile-change-decision",
    ),
    path(
        f"{ORG}people/self-service-settings",
        self_service_api.SelfServiceSettingsView.as_view(),
        name="people-self-service-settings",
    ),
    path(
        f"{WORKER}/self-service",
        self_service_api.WorkerSelfServiceView.as_view(),
        name="people-worker-self-service",
    ),
    path(
        f"{WORKER}/reveal-bank",
        reveal_api.RevealBankView.as_view(),
        name="people-worker-reveal-bank",
    ),
    # Worker classification (N-11-T08).
    path(CLASSIFICATIONS, C.ClassificationListView.as_view(), name="people-classifications"),
    path(
        f"{CLASSIFICATIONS}/guidance",
        C.ClassificationGuidanceView.as_view(),
        name="people-classifications-guidance",
    ),
    path(
        f"{CLASSIFICATIONS}/badges",
        C.ClassificationBadgesView.as_view(),
        name="people-classifications-badges",
    ),
    path(
        f"{CLASSIFICATIONS}/history",
        C.ClassificationHistoryView.as_view(),
        name="people-classifications-history",
    ),
    path(ASSESSMENT, C.ClassificationDetailView.as_view(), name="people-classification"),
    path(
        f"{ASSESSMENT}/answers/<str:question>",
        C.ClassificationAnswerView.as_view(),
        name="people-classification-answer",
    ),
    path(
        f"{ASSESSMENT}/answers/<str:question>/evidence",
        C.ClassificationEvidenceView.as_view(),
        name="people-classification-evidence",
    ),
    path(
        f"{ASSESSMENT}/suggestion",
        C.ClassificationSuggestionView.as_view(),
        name="people-classification-suggestion",
    ),
    path(
        f"{ASSESSMENT}/determination",
        C.ClassificationDeterminationView.as_view(),
        name="people-classification-determination",
    ),
    # Onboarding / offboarding (M-04-T10).
    path(f"{ORG}people/checklists", B.ChecklistListView.as_view(), name="people-checklists"),
    path(CHECKLIST, B.ChecklistDetailView.as_view(), name="people-checklist"),
    path(
        f"{CHECKLIST}/items/<slug:code>",
        B.ChecklistItemView.as_view(),
        name="people-checklist-item",
    ),
    path(f"{ORG}people/td1", B.TD1ListView.as_view(), name="people-td1"),
    path(f"{ORG}people/td1/preview", B.TD1PreviewView.as_view(), name="people-td1-preview"),
    path(TD1, B.TD1DetailView.as_view(), name="people-td1-claim"),
    path(f"{TD1}/signed-forms", B.TD1SignedFormsView.as_view(), name="people-td1-signed-forms"),
    path(
        f"{ORG}people/direct-deposit",
        B.DirectDepositListView.as_view(),
        name="people-direct-deposit",
    ),
    path(
        f"{DEPOSIT}/documents",
        B.DirectDepositDocumentView.as_view(),
        name="people-direct-deposit-documents",
    ),
    path(
        f"{DEPOSIT}/verify",
        B.DirectDepositVerifyView.as_view(),
        name="people-direct-deposit-verify",
    ),
    path(
        f"{DEPOSIT}/reject",
        B.DirectDepositRejectView.as_view(),
        name="people-direct-deposit-reject",
    ),
    path(f"{ORG}people/offboarding", B.OffboardingView.as_view(), name="people-offboarding"),
    path(
        f"{ORG}people/offboarding/preview",
        B.OffboardingPreviewView.as_view(),
        name="people-offboarding-preview",
    ),
]
