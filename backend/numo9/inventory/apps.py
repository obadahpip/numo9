from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _

#: The product whose activation creates the default location (U-01 product code).
INVENTORY_PRODUCT = "inventory"
#: The record types of the stock locations' audit history (H-03-T14).
LOCATION_AUDIT_TYPES = ("inventory.Location",)
#: The record types of the stock documents' audit history (H-04-T19).
STOCK_AUDIT_TYPES = (
    "inventory.StockAdjustment",
    "inventory.StockTransfer",
    "inventory.AdjustmentReason",
    "inventory.CostingSettings",
    "inventory.LandedCostAllocation",
    "inventory.TrackingSettings",
    "inventory.ReorderRule",
    "inventory.StockTake",
    "inventory.BillOfMaterials",
    "inventory.AssemblyBuild",
)


class InventoryConfig(AppConfig):
    """Stock (H-03 onwards): locations and the cached stock level per item × location. The
    items catalog (H-01, H-02) stays in ``numo9.items``; movements (H-04) and costing (H-05)
    build on this app."""

    name = "numo9.inventory"
    label = "inventory"
    verbose_name = _("Inventory")

    def ready(self) -> None:
        from numo9.entitlements.activation import on_activation

        # The first time an organisation is entitled to Inventory it gets the "Main" default
        # location (H-03-T02).
        on_activation(INVENTORY_PRODUCT, _seed_default_location)
        # … and the six system adjustment reasons with their accounts (H-04-T04).
        on_activation(INVENTORY_PRODUCT, _seed_reasons)

        # The default reorder formulas of the Formula Registry, re-seeded after every migrate
        # and flush (H-11-T05; migration 0029 seeds them first).
        from numo9.formulas.seeding import declare

        from .eoq_formulas import DEFAULTS as EOQ_DEFAULT_FORMULAS
        from .pricing_formulas import DEFAULTS as MARGIN_DEFAULT_FORMULAS

        declare(*EOQ_DEFAULT_FORMULAS)
        # … and the margin formulas of H-12-T03 (migration 0031 seeds them first).
        declare(*MARGIN_DEFAULT_FORMULAS)

        # The EOQ engine answers the reorder suggestions' "use EOQ" rules (H-11-T10).
        from .eoq import engine_scope, eoq_for_rule
        from .suggestions import set_eoq_provider

        set_eoq_provider(eoq_for_rule, engine_scope)

        from .analytics_actions import set_markdown_provider
        from .pricing_markdown import ScenarioMarkdown

        # Movement & cover's markdown action opens a draft price scenario (H-12-T09 replaces the
        # H-10-T06 stub).
        set_markdown_provider(ScenarioMarkdown())

        from numo9.audit.query import register_scope

        # The locations' history in the audit viewer: ``?scope=locations`` (H-03-T14).
        register_scope("locations", LOCATION_AUDIT_TYPES)
        # Adjustments, transfers and reasons: ``?scope=stock`` (H-04-T19).
        register_scope("stock", STOCK_AUDIT_TYPES)

        from .search import register as register_search

        # Adjustments and transfers in the global search (H-04-T19).
        register_search()

        # The dashboard tile "Top 5 items by margin" (H-09-T11, K-05 widget library).
        from .analytics_widget import register as register_widget

        register_widget()

        from numo9.tenancy.sweep import SWEEP_FACTORIES

        # Rows the tenant-isolation sweep makes for the stock endpoints (H-03-T08, H-04-T13).
        SWEEP_FACTORIES["inventory.Location"] = _sweep_location
        SWEEP_FACTORIES["inventory.StockMovement"] = _sweep_movement
        SWEEP_FACTORIES["inventory.StockAdjustment"] = _sweep_adjustment
        SWEEP_FACTORIES["inventory.StockTransfer"] = _sweep_transfer
        SWEEP_FACTORIES["inventory.LandedCostAllocation"] = _sweep_landed_cost
        SWEEP_FACTORIES["inventory.CostingSettings"] = _sweep_costing_settings
        SWEEP_FACTORIES["inventory.Batch"] = _sweep_batch
        SWEEP_FACTORIES["inventory.SerialNumber"] = _sweep_serial
        SWEEP_FACTORIES["inventory.TrackingSettings"] = _sweep_tracking_settings
        SWEEP_FACTORIES["inventory.LineTracking"] = _sweep_line_tracking
        SWEEP_FACTORIES["inventory.ReorderRule"] = _sweep_reorder_rule
        SWEEP_FACTORIES["inventory.LowStockAlert"] = _sweep_low_stock_alert
        SWEEP_FACTORIES["inventory.StockTake"] = _sweep_stock_take
        SWEEP_FACTORIES["inventory.BillOfMaterials"] = _sweep_bom
        SWEEP_FACTORIES["inventory.AssemblyBuild"] = _sweep_build
        SWEEP_FACTORIES["inventory.SalesFactState"] = _sweep_fact_state  # H-09 analytics
        SWEEP_FACTORIES["inventory.SalesItemFact"] = _sweep_fact
        SWEEP_FACTORIES["inventory.AnalyticsSettings"] = _sweep_analytics_settings
        SWEEP_FACTORIES["inventory.StockDailySnapshot"] = _sweep_snapshot  # H-10 analytics
        SWEEP_FACTORIES["inventory.EoqParameters"] = _sweep_eoq_parameters  # H-11 EOQ
        SWEEP_FACTORIES["inventory.EoqSettings"] = _sweep_eoq_settings
        SWEEP_FACTORIES["inventory.PriceScenario"] = _sweep_scenario  # H-12 pricing
        SWEEP_FACTORIES["inventory.VariableCostRule"] = _sweep_cost_rule

        from numo9.items.guards import TRACKING_PROBES

        # An item with stock movements keeps its batch / serial tracking mode (H-06-T02).
        TRACKING_PROBES.append(_has_stock_movements)

        from numo9.purchases.stock import set_sink

        from .hooks import InventorySink

        # Goods receipts of tracked items move stock and post Dr Inventory / Cr GRNI (H-04-T06).
        set_sink(InventorySink())

        # The exceptions-engine rule INVENTORY_GL_MISMATCH (H-04-T17, K-09 registry).
        from . import rules  # noqa: F401
        from .asof import MovementLedgerProvider
        from .stock import set_as_of_provider

        # The back-dated stock check reads the movement history (H-03-T06).
        set_as_of_provider(MovementLedgerProvider())

        from .costing import set_costing_service
        from .ledger_costing import LedgerCostingService

        # Moving average / FIFO replace H-04's fixed-cost stub (H-05-T08).
        set_costing_service(LedgerCostingService())

        from . import stock_reports  # noqa: F401 — registers the stock reports (H-07-T06 … T08)
        from .reorder import on_level_change
        from .stock import add_level_observer

        # Low-stock alerts are evaluated once every stock change commits (H-07-T03).
        add_level_observer(on_level_change)


def _has_stock_movements(item: Any) -> bool:
    from .models import StockMovement

    return bool(StockMovement._base_manager.filter(item_id=item.pk).exists())


def _seed_reasons(organisation: Any) -> None:
    from .reasons import ensure_reasons

    ensure_reasons(organisation)


def _seed_default_location(organisation: Any) -> None:
    from .locations import seed_default_location

    seed_default_location(organisation)


def _sweep_location(organisation: Any) -> Any:
    import uuid

    from .models import Location

    made = Location(organisation=organisation, code=f"SW-{uuid.uuid4().hex[:8]}", name="Sweep")
    made.save()
    return made


def _sweep_movement(organisation: Any) -> Any:
    import datetime as dt
    import uuid
    from decimal import Decimal

    from numo9.items.models import Item, ItemType

    from .models import MovementType, StockMovement

    item = Item(
        organisation=organisation,
        code=f"SW-{uuid.uuid4().hex[:8]}",
        name="Sweep item",
        type=ItemType.TRACKED,
    )
    item.save()
    made = StockMovement(
        organisation=organisation,
        item=item,
        location=_sweep_location(organisation),
        date=dt.date(2026, 1, 1),
        type=MovementType.RECEIPT,
        base_qty=Decimal(1),
    )
    made.save()
    return made


def _sweep_adjustment(organisation: Any) -> Any:
    import datetime as dt

    from .models import StockAdjustment

    made = StockAdjustment(
        organisation=organisation, date=dt.date(2026, 1, 1), location=_sweep_location(organisation)
    )
    made.save()
    return made


def _sweep_transfer(organisation: Any) -> Any:
    import datetime as dt

    from .models import StockTransfer

    made = StockTransfer(
        organisation=organisation,
        date=dt.date(2026, 1, 1),
        from_location=_sweep_location(organisation),
        to_location=_sweep_location(organisation),
    )
    made.save()
    return made


def _sweep_landed_cost(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.purchases.apps import _sweep_supplier
    from numo9.purchases.models import Bill, BillLine
    from numo9.tenancy.context import org_context

    from .models import LandedCostAllocation

    with org_context(organisation):
        bill = Bill(
            organisation=organisation,
            contact=_sweep_supplier(organisation),
            date=dt.date(2026, 6, 15),
            due_date=dt.date(2026, 7, 15),
        )
        bill.save()
        line = BillLine(organisation=organisation, document=bill, quantity=1, unit_price=1)
        line.save()
        made = LandedCostAllocation(
            organisation=organisation, bill_line=line, amount=Decimal(1), date=bill.date
        )
        made.save()
        return made


def _sweep_costing_settings(organisation: Any) -> Any:
    import datetime as dt

    from .models import CostingSettings

    made = CostingSettings(organisation=organisation, effective_from=dt.date(2000, 1, 1))
    made.save()
    return made


def _sweep_tracked_item(organisation: Any, mode: str) -> Any:
    import uuid

    from numo9.items.models import Item, ItemType

    item = Item(
        organisation=organisation,
        code=f"SW-{uuid.uuid4().hex[:8]}",
        name="Sweep item",
        type=ItemType.TRACKED,
        tracking_mode=mode,
    )
    item.save()
    return item


def _sweep_batch(organisation: Any) -> Any:
    from .models import Batch

    made = Batch(
        organisation=organisation, item=_sweep_tracked_item(organisation, "batch"), number="SW-1"
    )
    made.save()
    return made


def _sweep_serial(organisation: Any) -> Any:
    from .models import SerialNumber

    made = SerialNumber(
        organisation=organisation,
        item=_sweep_tracked_item(organisation, "serial"),
        number="SW-1",
        location=_sweep_location(organisation),
    )
    made.save()
    return made


def _sweep_tracking_settings(organisation: Any) -> Any:
    from .models import TrackingSettings

    made = TrackingSettings(organisation=organisation)
    made.save()
    return made


def _sweep_line_tracking(organisation: Any) -> Any:
    import uuid

    from .models import LineTracking

    made = LineTracking(
        organisation=organisation,
        source_type="sales.invoice_revision",
        source_line_id=str(uuid.uuid4()),
        tracking={"serials": ["SW-1"]},
    )
    made.save()
    return made


def _sweep_eoq_parameters(organisation: Any) -> Any:
    from .models import EoqParameters

    made = EoqParameters(organisation=organisation, item=_sweep_tracked_item(organisation, "none"))
    made.save()
    return made


def _sweep_eoq_settings(organisation: Any) -> Any:
    from .eoq_derive import settings_of

    return settings_of(organisation)


def _sweep_reorder_rule(organisation: Any) -> Any:
    from decimal import Decimal

    from .models import ReorderRule

    made = ReorderRule(
        organisation=organisation,
        item=_sweep_tracked_item(organisation, "none"),
        location=_sweep_location(organisation),
        reorder_point=Decimal(1),
    )
    made.save()
    return made


def _sweep_low_stock_alert(organisation: Any) -> Any:
    from .models import LowStockAlert

    made = LowStockAlert(
        organisation=organisation,
        item=_sweep_tracked_item(organisation, "none"),
        location=_sweep_location(organisation),
    )
    made.save()
    return made


def _sweep_stock_take(organisation: Any) -> Any:
    from .models import StockTake

    made = StockTake(organisation=organisation, location=_sweep_location(organisation))
    made.save()
    return made


def _sweep_bom(organisation: Any) -> Any:
    import datetime as dt

    from .assembly_models import BillOfMaterials

    made = BillOfMaterials(
        organisation=organisation,
        item=_sweep_tracked_item(organisation, "none"),
        effective_from=dt.date(2026, 1, 1),
    )
    made.save()
    return made


def _sweep_build(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from .assembly_models import AssemblyBuild

    bom = _sweep_bom(organisation)
    made = AssemblyBuild(
        organisation=organisation,
        bom=bom,
        item=bom.item,
        location=_sweep_location(organisation),
        date=dt.date(2026, 1, 1),
        quantity=Decimal(1),
    )
    made.save()
    return made


def _sweep_fact_state(organisation: Any) -> Any:
    from django.utils import timezone

    from .analytics_models import SalesFactState

    made, _ = SalesFactState._base_manager.get_or_create(  # one per organisation
        organisation=organisation, defaults={"built_at": timezone.now()}
    )
    return made


def _sweep_fact(organisation: Any) -> Any:
    import datetime as dt
    import uuid
    from decimal import Decimal

    from numo9.purchases.apps import _sweep_supplier

    from .analytics_models import FactDocument, FactKind, SalesItemFact

    item = _sweep_tracked_item(organisation, "none")
    made = SalesItemFact(
        organisation=organisation,
        date=dt.date(2026, 1, 1),
        kind=FactKind.INVOICE,
        item=item,
        customer=_sweep_supplier(organisation),
        item_type=item.type,
        qty_base=Decimal(1),
        revenue_base=Decimal(10),
        cogs_base=Decimal(5),
        document_type=FactDocument.INVOICE,
        document_id=uuid.uuid4(),
        line_id=uuid.uuid4(),
    )
    made.save()
    return made


def _sweep_snapshot(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from .analytics_models import StockDailySnapshot

    item = _sweep_tracked_item(organisation, "none")
    made = StockDailySnapshot(
        organisation=organisation,
        date=dt.date(2026, 1, 1),
        item=item,
        location=_sweep_location(organisation),
        qty=Decimal(1),
        value=Decimal(5),
    )
    made.save(force_insert=True)
    return made


def _sweep_scenario(organisation: Any) -> Any:
    import datetime as dt

    from .pricing_models import PriceScenario

    made = PriceScenario(
        organisation=organisation,
        name="Sweep scenario",
        baseline_from=dt.date(2026, 1, 1),
        baseline_to=dt.date(2026, 3, 31),
    )
    made.save()
    return made


def _sweep_cost_rule(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from .pricing_models import VariableCostRule

    existing = VariableCostRule._base_manager.filter(
        organisation=organisation, scope="organisation", kind="commission", deleted_at__isnull=True
    ).first()
    if existing is not None:  # one live rule of a kind per scope and period
        return existing
    made = VariableCostRule(
        organisation=organisation,
        scope="organisation",
        kind="commission",
        basis="pct_revenue",
        value=Decimal(5),
        effective_from=dt.date(2026, 1, 1),
    )
    made.save()
    return made


def _sweep_analytics_settings(organisation: Any) -> Any:
    from .analytics_models import AnalyticsSettings

    made, _ = AnalyticsSettings._base_manager.get_or_create(organisation=organisation)
    return made
