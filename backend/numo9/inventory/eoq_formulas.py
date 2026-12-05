"""Numo9's default reorder formulas in the Formula Registry (H-11-T05, ADR-0014).

Seeded at platform scope, approved, labelled "Numo9 default — replace with client formula"
(migration inventory 0029; re-seeded after every migrate / flush via ``declare``). The client's
EOQ equation (Agreement 9.1(b)) is loaded as a new approved version and wins by resolution
(``docs/user-guide/eoq.md`` — how to replace the formula):

- ``inventory.eoq`` — Wilson economic order quantity √(2·D·S/H): D annual demand (units/year),
  S ordering cost (CAD/order), H holding cost (CAD/unit/year, above 0);
- ``inventory.safety_stock`` — z × σ_d × √L: z the service-level factor (norm_ppf of the service
  level), σ_d the standard deviation of daily demand (units/day), L the lead time (days);
- ``inventory.reorder_point`` — d × L + SS: d the average daily demand (units/day), L the lead time
  (days), SS the safety stock (units).
"""

from __future__ import annotations

from numo9.formulas.seeding import DefaultFormula

EOQ_KEY = "inventory.eoq"
SAFETY_STOCK_KEY = "inventory.safety_stock"
REORDER_POINT_KEY = "inventory.reorder_point"

EOQ = DefaultFormula(
    key=EOQ_KEY,
    name="Economic order quantity (Wilson)",
    description="How much to order at a time: √(2 × annual demand × ordering cost ÷ holding cost).",
    expression="sqrt(2*D*S/H)",
    inputs=[
        {"name": "D", "label": "Annual demand", "unit": "units/year", "min": "0", "sample": "1200"},
        {"name": "S", "label": "Ordering cost", "unit": "CAD/order", "min": "0", "sample": "50"},
        {
            "name": "H",
            "label": "Holding cost",
            "unit": "CAD/unit/year",
            "min": "0",
            "exclusive_min": True,
            "sample": "2",
        },
    ],
    output_unit="units/order",
)

SAFETY_STOCK = DefaultFormula(
    key=SAFETY_STOCK_KEY,
    name="Safety stock",
    description="Stock kept against demand swings during the lead time: z × σ_d × √L.",
    expression="z*sigma_d*sqrt(L)",
    inputs=[
        {"name": "z", "label": "Service-level factor", "unit": "z", "min": "0", "sample": "1.645"},
        {
            "name": "sigma_d",
            "label": "Std. deviation of daily demand",
            "unit": "units/day",
            "min": "0",
            "sample": "3",
        },
        {"name": "L", "label": "Lead time", "unit": "days", "min": "0", "sample": "9"},
    ],
    output_unit="units",
)

REORDER_POINT = DefaultFormula(
    key=REORDER_POINT_KEY,
    name="Reorder point",
    description="Order when stock falls to demand during the lead time plus safety stock.",
    expression="d*L + SS",
    inputs=[
        {"name": "d", "label": "Average daily demand", "unit": "units/day", "min": "0",
         "sample": "3.2877"},
        {"name": "L", "label": "Lead time", "unit": "days", "min": "0", "sample": "14"},
        {"name": "SS", "label": "Safety stock", "unit": "units", "min": "0", "sample": "14.805"},
    ],
    output_unit="units",
)  # fmt: skip

DEFAULTS = (EOQ, SAFETY_STOCK, REORDER_POINT)
