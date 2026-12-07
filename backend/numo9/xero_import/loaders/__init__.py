"""The loaders of the Xero importer (T-01-T31 … T43), registered with the dry-run engine.

``register_all()`` (called from ``XeroImportConfig.ready``) registers each loader with
``dryrun.register_loader(name, export_types, order, run)``: the dry run runs them in a
rolled-back transaction and the import orchestrator (T-01-T44) runs them for real, in the same
order. Each ``run(batch, context)`` writes through the real services and returns a
``LoaderReport``.
"""

from __future__ import annotations

from importlib import import_module

from ..dryrun import register_loader

#: Loader modules in dependency order (each has NAME, ORDER, EXPORT_TYPES or NAME, run).
MODULES: tuple[str, ...] = (
    "accounts",
    "bank_accounts",
    "contacts",
    "items",
    "opening",
    "open_receivables",
    "open_payables",
    "opening_post",
    "sales",
    "receivable_payments",
    "bills",
    "payable_payments",
    "journals",
    "bank_lines",
    "fixed_assets",
    "payroll_ytd",
)


def register_all() -> None:
    for name in MODULES:
        module = import_module(f"{__name__}.{name}")
        register_loader(
            module.NAME, getattr(module, "EXPORT_TYPES", (module.NAME,)), module.ORDER, module.run
        )
