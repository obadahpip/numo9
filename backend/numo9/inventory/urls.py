"""Stock routes, under /api/v1/: locations, stock levels and stock cards (H-03-T08)."""

from django.urls import path

from . import (
    analytics_api,
    analytics_movement_api,
    api,
    assembly_api,
    costing_api,
    documents_api,
    eoq_api,
    pricing_api,
    reorder_api,
    stocktake_api,
    tracking_api,
)

ORG = "o/<uuid:org>/inventory/"
LOCATION = f"{ORG}locations/<uuid:public_id>"

urlpatterns = [
    path(f"{ORG}locations", api.LocationListView.as_view(), name="inventory-locations"),
    path(LOCATION, api.LocationDetailView.as_view(), name="inventory-location"),
    path(
        f"{LOCATION}/archive", api.LocationArchiveView.as_view(), name="inventory-location-archive"
    ),
    path(
        f"{LOCATION}/restore", api.LocationRestoreView.as_view(), name="inventory-location-restore"
    ),
    path(
        f"{LOCATION}/make-default",
        api.LocationMakeDefaultView.as_view(),
        name="inventory-location-make-default",
    ),
    path(f"{ORG}stock-levels", api.StockLevelListView.as_view(), name="inventory-stock-levels"),
    path(
        f"{ORG}items/<uuid:public_id>/stock-card",
        api.StockCardView.as_view(),
        name="inventory-item-stock-card",
    ),
    path(
        f"{ORG}credit-notes/<uuid:public_id>/returns",
        api.CreditNoteReturnsView.as_view(),
        name="inventory-credit-note-returns",
    ),
]

# Stock adjustments, transfers and movements (H-04-T13).
for kind, views in (
    (
        "adjustments",
        (
            documents_api.AdjustmentListView,
            documents_api.AdjustmentDetailView,
            documents_api.AdjustmentPostView,
            documents_api.AdjustmentReverseView,
        ),
    ),
    (
        "transfers",
        (
            documents_api.TransferListView,
            documents_api.TransferDetailView,
            documents_api.TransferPostView,
            documents_api.TransferReverseView,
        ),
    ),
):
    listing, detail, post, reverse = views
    one = f"{ORG}{kind}/<uuid:public_id>"
    urlpatterns += [
        path(f"{ORG}{kind}", listing.as_view(), name=f"inventory-{kind}"),
        path(one, detail.as_view(), name=f"inventory-{kind}-detail"),
        path(f"{one}/post", post.as_view(), name=f"inventory-{kind}-post"),
        path(f"{one}/reverse", reverse.as_view(), name=f"inventory-{kind}-reverse"),
    ]

urlpatterns += [
    path(
        f"{ORG}adjustment-reasons",
        documents_api.ReasonListView.as_view(),
        name="inventory-adjustment-reasons",
    ),
    path(f"{ORG}movements", documents_api.MovementListView.as_view(), name="inventory-movements"),
    path(
        f"{ORG}movements/<uuid:public_id>",
        documents_api.MovementDetailView.as_view(),
        name="inventory-movement",
    ),
]

# Costing (H-05-T12): settings, landed cost, "Why this cost?".
urlpatterns += [
    path(
        f"{ORG}costing-settings",
        costing_api.CostingSettingsView.as_view(),
        name="inventory-costing-settings",
    ),
    path(
        f"{ORG}landed-costs",
        costing_api.LandedCostListView.as_view(),
        name="inventory-landed-costs",
    ),
    path(
        f"{ORG}landed-costs/preview",
        costing_api.LandedCostPreviewView.as_view(),
        name="inventory-landed-costs-preview",
    ),
    path(
        f"{ORG}landed-costs/receipts",
        costing_api.LandedCostReceiptsView.as_view(),
        name="inventory-landed-costs-receipts",
    ),
    path(
        f"{ORG}landed-costs/<uuid:public_id>/reverse",
        costing_api.LandedCostReverseView.as_view(),
        name="inventory-landed-costs-reverse",
    ),
    path(
        f"{ORG}movements/<uuid:public_id>/cost-explain",
        costing_api.MovementCostExplainView.as_view(),
        name="inventory-movement-cost-explain",
    ),
]

# Batches and serial numbers (H-06-T10): lists, traces, FEFO suggestion, settings, line tracking.
urlpatterns += [
    path(f"{ORG}batches", tracking_api.BatchListView.as_view(), name="inventory-batches"),
    path(
        f"{ORG}batches/suggest",
        tracking_api.BatchSuggestView.as_view(),
        name="inventory-batches-suggest",
    ),
    path(
        f"{ORG}batches/<uuid:public_id>",
        tracking_api.BatchDetailView.as_view(),
        name="inventory-batch",
    ),
    path(
        f"{ORG}batches/<uuid:public_id>/trace",
        tracking_api.BatchTraceView.as_view(),
        name="inventory-batch-trace",
    ),
    path(f"{ORG}serials", tracking_api.SerialListView.as_view(), name="inventory-serials"),
    path(
        f"{ORG}serials/<uuid:public_id>",
        tracking_api.SerialDetailView.as_view(),
        name="inventory-serial",
    ),
    path(
        f"{ORG}serials/<uuid:public_id>/trace",
        tracking_api.SerialTraceView.as_view(),
        name="inventory-serial-trace",
    ),
    path(
        f"{ORG}tracking-settings",
        tracking_api.TrackingSettingsView.as_view(),
        name="inventory-tracking-settings",
    ),
    path(
        f"{ORG}line-tracking",
        tracking_api.LineTrackingView.as_view(),
        name="inventory-line-tracking",
    ),
]

# Reorder rules, low-stock alerts, suggestions and draft POs (H-07-T11).
urlpatterns += [
    path(
        f"{ORG}reorder-rules",
        reorder_api.ReorderRuleListView.as_view(),
        name="inventory-reorder-rules",
    ),
    path(
        f"{ORG}items/<uuid:public_id>/reorder-rules",
        reorder_api.ItemReorderRulesView.as_view(),
        name="inventory-item-reorder-rules",
    ),
    path(
        f"{ORG}low-stock-alerts",
        reorder_api.LowStockAlertListView.as_view(),
        name="inventory-low-stock-alerts",
    ),
    path(
        f"{ORG}reorder/suggestions",
        reorder_api.SuggestionListView.as_view(),
        name="inventory-reorder-suggestions",
    ),
    path(
        f"{ORG}reorder/purchase-orders",
        reorder_api.CreatePurchaseOrdersView.as_view(),
        name="inventory-reorder-purchase-orders",
    ),
    path(
        f"{ORG}stock-take-settings",
        reorder_api.StockTakeSettingsView.as_view(),
        name="inventory-stock-take-settings",
    ),
]

# Stock takes (H-07-T11): list, detail and the workflow steps.
TAKE = f"{ORG}stock-takes/<uuid:public_id>"
urlpatterns += [
    path(
        f"{ORG}stock-takes", stocktake_api.StockTakeListView.as_view(), name="inventory-stock-takes"
    ),
    path(TAKE, stocktake_api.StockTakeDetailView.as_view(), name="inventory-stock-take"),
    path(
        f"{TAKE}/sheet",
        stocktake_api.StockTakeSheetView.as_view(),
        name="inventory-stock-take-sheet",
    ),
    *(
        path(f"{TAKE}/{step}", view.as_view(), name=f"inventory-stock-take-{step}")
        for step, view in (
            ("start", stocktake_api.StockTakeStartView),
            ("count", stocktake_api.StockTakeCountView),
            ("lines", stocktake_api.StockTakeAddLineView),
            ("submit", stocktake_api.StockTakeSubmitView),
            ("reopen", stocktake_api.StockTakeReopenView),
            ("approve", stocktake_api.StockTakeApproveView),
            ("cancel", stocktake_api.StockTakeCancelView),
        )
    ),
]

# Simple assemblies (H-08-T07): bills of materials, roll-up, max-buildable, builds.
BOM = f"{ORG}boms/<uuid:public_id>"
BUILD = f"{ORG}builds/<uuid:public_id>"
urlpatterns += [
    path(f"{ORG}boms", assembly_api.BomListView.as_view(), name="inventory-boms"),
    path(BOM, assembly_api.BomDetailView.as_view(), name="inventory-bom"),
    path(f"{BOM}/activate", assembly_api.BomActivateView.as_view(), name="inventory-bom-activate"),
    path(f"{BOM}/archive", assembly_api.BomArchiveView.as_view(), name="inventory-bom-archive"),
    path(
        f"{BOM}/new-version",
        assembly_api.BomNewVersionView.as_view(),
        name="inventory-bom-new-version",
    ),
    path(f"{BOM}/roll-up", assembly_api.BomRollUpView.as_view(), name="inventory-bom-roll-up"),
    path(
        f"{BOM}/max-buildable",
        assembly_api.BomMaxBuildableView.as_view(),
        name="inventory-bom-max-buildable",
    ),
    path(f"{ORG}builds", assembly_api.BuildListView.as_view(), name="inventory-builds"),
    path(BUILD, assembly_api.BuildDetailView.as_view(), name="inventory-build"),
    path(f"{BUILD}/post", assembly_api.BuildPostView.as_view(), name="inventory-build-post"),
    path(
        f"{BUILD}/unbuild", assembly_api.BuildUnbuildView.as_view(), name="inventory-build-unbuild"
    ),
]

# Inventory analytics (H-09): rankings, their lines and export, ABC settings (T08), freshness
# and refresh of the sales fact snapshot (T05), the item's Analytics tab (T10).
urlpatterns += [
    path(
        f"{ORG}analytics/rankings",
        analytics_api.RankingsView.as_view(),
        name="inventory-analytics-rankings",
    ),
    path(
        f"{ORG}analytics/rankings/export",
        analytics_api.RankingsExportView.as_view(),
        name="inventory-analytics-rankings-export",
    ),
    path(
        f"{ORG}analytics/rankings/lines",
        analytics_api.RankingLinesView.as_view(),
        name="inventory-analytics-ranking-lines",
    ),
    path(
        f"{ORG}analytics/settings",
        analytics_api.AnalyticsSettingsView.as_view(),
        name="inventory-analytics-settings",
    ),
    path(
        f"{ORG}items/<uuid:public_id>/analytics",
        analytics_api.ItemAnalyticsView.as_view(),
        name="inventory-item-analytics",
    ),
    path(
        f"{ORG}analytics/freshness",
        analytics_api.AnalyticsFreshnessView.as_view(),
        name="inventory-analytics-freshness",
    ),
    path(
        f"{ORG}analytics/refresh",
        analytics_api.AnalyticsRefreshView.as_view(),
        name="inventory-analytics-refresh",
    ),
]

# Stock-movement analysis (H-10-T07): the movement & cover table, its export and its actions.
urlpatterns += [
    path(
        f"{ORG}analytics/movement",
        analytics_movement_api.MovementView.as_view(),
        name="inventory-analytics-movement",
    ),
    path(
        f"{ORG}analytics/movement/export",
        analytics_movement_api.MovementExportView.as_view(),
        name="inventory-analytics-movement-export",
    ),
    path(
        f"{ORG}analytics/movement/write-downs",
        analytics_movement_api.WriteDownView.as_view(),
        name="inventory-analytics-movement-write-downs",
    ),
    path(
        f"{ORG}analytics/movement/markdown",
        analytics_movement_api.MarkdownView.as_view(),
        name="inventory-analytics-movement-markdown",
    ),
    # H-11-T11: EOQ parameters, derivation, the engine's suggestion and the EOQ settings.
    path(f"{ORG}eoq-parameters", eoq_api.EoqParametersView.as_view(), name="inventory-eoq-params"),
    path(
        f"{ORG}eoq-parameters/derive",
        eoq_api.EoqDeriveView.as_view(),
        name="inventory-eoq-params-derive",
    ),
    path(f"{ORG}eoq/suggest", eoq_api.EoqSuggestView.as_view(), name="inventory-eoq-suggest"),
    path(f"{ORG}eoq-settings", eoq_api.EoqSettingsView.as_view(), name="inventory-eoq-settings"),
]

# Margins & price scenarios (H-12-T10): the margins pivot, scenarios with projection, comparison
# and apply, variable cost rules and the guard-rail setting.
SCENARIO = f"{ORG}price-scenarios/<uuid:public_id>"
urlpatterns += [
    path(f"{ORG}analytics/margins", pricing_api.MarginsView.as_view(), name="inventory-margins"),
    path(
        f"{ORG}price-scenarios", pricing_api.ScenarioListView.as_view(), name="inventory-scenarios"
    ),
    path(
        f"{ORG}price-scenarios/compare",
        pricing_api.ScenarioCompareView.as_view(),
        name="inventory-scenarios-compare",
    ),
    path(SCENARIO, pricing_api.ScenarioDetailView.as_view(), name="inventory-scenario"),
    path(
        f"{SCENARIO}/project",
        pricing_api.ScenarioProjectView.as_view(),
        name="inventory-scenario-project",
    ),
    path(
        f"{SCENARIO}/apply",
        pricing_api.ScenarioApplyView.as_view(),
        name="inventory-scenario-apply",
    ),
    path(
        f"{SCENARIO}/apply/<uuid:job_id>",
        pricing_api.ScenarioApplyJobView.as_view(),
        name="inventory-scenario-apply-job",
    ),
    path(
        f"{ORG}pricing/variable-costs",
        pricing_api.RuleListView.as_view(),
        name="inventory-variable-costs",
    ),
    path(
        f"{ORG}pricing/variable-costs/<uuid:public_id>",
        pricing_api.RuleDetailView.as_view(),
        name="inventory-variable-cost",
    ),
    path(
        f"{ORG}pricing/settings",
        pricing_api.PricingSettingsView.as_view(),
        name="inventory-pricing-settings",
    ),
]
