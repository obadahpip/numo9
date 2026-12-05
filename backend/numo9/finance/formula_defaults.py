"""Numo9's default credit-terms formula in the Formula Registry (FN-04-T04, ADR-0014).

``finance.cost_of_forgoing_discount`` — the effective annual cost of not taking an early-payment
discount (EXTRA X9, the bill's "pay now or later" banner, FN-04-T05):

    (d / (1 − d)) × (365 / (N − D))

d the discount as a fraction (2 % → 0.02), N the net days (the day the bill is due), D the
discount days (the end of the discount window); the result is a fraction a year (0.3724 → 37.24 %).
2/10 net 30: 0.02 / 0.98 × 365 / 20 = 0.372449 → 37.24 %.

Seeded at platform scope, approved, labelled "Numo9 default — replace with client formula"
(migration finance 0020; re-seeded after every migrate / flush via ``declare`` in
``FinanceConfig.ready``). The client's version is loaded as a new approved version and wins by the
registry's resolution order — the figure and the banner follow it without a code change.
"""

from __future__ import annotations

from numo9.formulas.seeding import DefaultFormula

COST_OF_FORGOING_KEY = "finance.cost_of_forgoing_discount"

COST_OF_FORGOING = DefaultFormula(
    key=COST_OF_FORGOING_KEY,
    name="Cost of forgoing a cash discount",
    description=(
        "Effective annual cost of paying on the due date instead of taking the early-payment "
        "discount: (d ÷ (1 − d)) × (365 ÷ (net days − discount days))."
    ),
    expression="(d/(1-d))*(365/(N-D))",
    inputs=[
        {"name": "d", "label": "Discount", "unit": "ratio", "min": "0", "max": "0.99",
         "sample": "0.02"},
        {"name": "N", "label": "Net days", "unit": "days", "min": "1", "sample": "30"},
        {"name": "D", "label": "Discount days", "unit": "days", "min": "0", "sample": "10"},
    ],
    output_unit="ratio/year",
)  # fmt: skip

DEFAULTS = (COST_OF_FORGOING,)
