"""Numo9's default margin formulas in the Formula Registry (H-12-T03, ADR-0014).

Seeded at platform scope, approved, labelled "Numo9 default — replace with client formula"
(migration inventory 0031; re-seeded after every migrate / flush via ``declare`` in
``InventoryConfig.ready``). The margin service (``numo9.inventory.margins``) resolves each key for
the organisation and evaluates it; a client formula loaded as a new approved version (organisation,
practice or platform) replaces the default by resolution — the version used is shown with the
figures:

- ``inventory.contribution_margin`` — R − C − V: revenue less COGS less the other variable costs
  (freight-out, commissions, payment processing, packaging…); fixed costs are excluded;
- ``inventory.cm_ratio`` — CM ÷ R: contribution margin as a share of revenue (a ratio; the screens
  show it × 100 as CM %); defined only for revenue above 0;
- ``inventory.gross_margin_pct`` — (R − C) ÷ R × 100: gross margin % (revenue above 0).

Revenue and COGS of a period can be negative (credit notes, cost corrections), so the inputs
of the contribution margin have no range; the ratios need revenue above 0 and the service answers
"not defined" otherwise without evaluating.
"""

from __future__ import annotations

from numo9.formulas.seeding import DefaultFormula

CM_KEY = "inventory.contribution_margin"
CM_RATIO_KEY = "inventory.cm_ratio"
GM_PCT_KEY = "inventory.gross_margin_pct"

CONTRIBUTION_MARGIN = DefaultFormula(
    key=CM_KEY,
    name="Contribution margin",
    description="Revenue less all variable costs (COGS and the other variable costs): R − C − V.",
    expression="R - C - V",
    inputs=[
        {"name": "R", "label": "Revenue", "unit": "CAD", "sample": "121500"},
        {"name": "C", "label": "Cost of goods sold", "unit": "CAD", "sample": "66510"},
        {"name": "V", "label": "Other variable costs", "unit": "CAD", "sample": "15660"},
    ],
    output_unit="CAD",
)

CM_RATIO = DefaultFormula(
    key=CM_RATIO_KEY,
    name="Contribution margin ratio",
    description="Contribution margin as a share of revenue: CM ÷ R.",
    expression="CM / R",
    inputs=[
        {"name": "CM", "label": "Contribution margin", "unit": "CAD", "sample": "39330"},
        {"name": "R", "label": "Revenue", "unit": "CAD", "min": "0", "exclusive_min": True,
         "sample": "121500"},
    ],
    output_unit="ratio",
)  # fmt: skip

GROSS_MARGIN_PCT = DefaultFormula(
    key=GM_PCT_KEY,
    name="Gross margin %",
    description="Gross profit as a percentage of revenue: (R − C) ÷ R × 100.",
    expression="(R - C) / R * 100",
    inputs=[
        {"name": "R", "label": "Revenue", "unit": "CAD", "min": "0", "exclusive_min": True,
         "sample": "121500"},
        {"name": "C", "label": "Cost of goods sold", "unit": "CAD", "sample": "66510"},
    ],
    output_unit="%",
)  # fmt: skip

DEFAULTS = (CONTRIBUTION_MARGIN, CM_RATIO, GROSS_MARGIN_PCT)
