# Formula Registry — developer guide

The shared foundation built by H-11 ([ADR-0014](../adr/0014-formula-registry.md)) and reused by
FN-04 (`finance.cost_of_forgoing_discount`), H-12 (contribution-margin keys), H-13
(`kpi.inventory.*`) and FN-05. App: `backend/numo9/formulas/`. User guide:
[EOQ: how much to order and when](../user-guide/eoq.md) §4.

## Modules

| Module | What it holds |
|---|---|
| `numo9.formulas.evaluator` | The pure safe evaluator: `parse`, `variables`, `evaluate`, `FormulaError`, `FUNCTIONS` |
| `numo9.formulas.models` | `Formula` (one version per key × owner), `FormulaScope`, `FormulaStatus`, `FormulaImmutable`, `DEFAULT_SOURCE_NOTE` |
| `numo9.formulas.validation` | `validate(expression, inputs, key=)`, `check_inputs(schema, values)`, `FormulaInvalid` |
| `numo9.formulas.services` | The public service API below |
| `numo9.formulas.seeding` | Default formulas: `DefaultFormula`, `declare`, `seed_operation` |
| `numo9.formulas.api` / `urls` | `/api/v1/o/<org>/formulas…` (CORE; `settings.formulas.view/manage/approve`) |
| `manage.py load_formula` | Load a formula from YAML as a new approved version (author ≠ approver) |

## Public service API

```python
from numo9.formulas import evaluate, FormulaError          # pure, no database
from numo9.formulas.services import (
    resolve, require, evaluate_formula, evaluate_version, version_ref,
    FormulaNotFound, FormulaResult,
)

# The approved version that applies to an organisation on a date (None if none):
# organisation → practices serving it (oldest assignment first) → platform; per level the latest
# effective_from <= on, then the highest version. Drafts and retired versions are never used.
formula = resolve("finance.cost_of_forgoing_discount", organisation=org, on=date)
formula = require(key, organisation=org, on=date)          # raises FormulaNotFound

# Evaluate it: declared ranges checked (formulas.input_range), then the evaluator.
result: FormulaResult = evaluate_version(formula, {"d": "0.02", "N": 30, "Dd": 10})
result = evaluate_formula(key, inputs, organisation=org, on=date)   # resolve + evaluate
result.value          # Decimal (34 significant digits; round it yourself)
result.inputs         # {name: str} — the inputs used
result.version_ref    # store next to the figure: {id, key, version, name, scope, owner,
                      #   is_default, approved_at}

# The pure evaluator (e.g. a z-value):
evaluate("norm_ppf(p)", {"p": Decimal("0.95")})            # Decimal("1.644853626951")
```

`FormulaError` (a `ValueError`) carries a stable `code` (`formulas.domain`,
`formulas.division_by_zero`, `formulas.overflow`, `formulas.input_range`,
`formulas.missing_input`, `formulas.timeout`…) and a translated `message`. A consumer decides what
a refusal means — H-11 withholds the suggestion, logs the code and inputs, and explains it to the
user (`numo9.inventory.eoq`).

Writing (used by the admin API; `user` is the acting person):
`create_draft(key=, name=, expression=, inputs=, effective_from=, output_unit=, description=,
source_note=, organisation=None, practice=None, user=None)`, `new_version_from(formula, user,
**changes)`, `update_draft(formula, user, **changes)`, `approve(formula, user)` (approver ≠ author;
a same-date approved version is retired), `retire(formula, user)`, `history(formula)`,
`visible(organisation)`. All validate and write audit events `formulas.formula.*`.

## Registering a default formula (data migration)

Declare the spec in your app and seed it with a migration that depends on
`("formulas", "0001_formulas")`; declaring it also re-seeds it after every migrate / test flush.

```python
# numo9/finance/formula_defaults.py
from numo9.formulas.seeding import DefaultFormula

COST_OF_FORGOING = DefaultFormula(
    key="finance.cost_of_forgoing_discount",
    name="Cost of forgoing a cash discount",
    expression="(d/(1-d))*(365/(N-Dd))",
    inputs=[
        {"name": "d", "label": "Discount", "unit": "ratio", "min": "0", "max": "0.99",
         "sample": "0.02"},
        {"name": "N", "label": "Net days", "unit": "days", "min": "1", "sample": "30"},
        {"name": "Dd", "label": "Discount days", "unit": "days", "min": "0", "sample": "10"},
    ],
    output_unit="ratio/year",
)

# numo9/finance/apps.py — FinanceConfig.ready()
from numo9.formulas.seeding import declare
from .formula_defaults import COST_OF_FORGOING
declare(COST_OF_FORGOING)

# numo9/finance/migrations/00NN_cost_of_forgoing_formula.py
from django.db import migrations
from numo9.formulas.seeding import seed_operation
from numo9.finance.formula_defaults import COST_OF_FORGOING

class Migration(migrations.Migration):
    dependencies = [("finance", "00MM_…"), ("formulas", "0001_formulas")]
    operations = [seed_operation(COST_OF_FORGOING)]
```

The default is created as platform **v1, approved by the system**, `is_default`, labelled "Numo9
default — replace with client formula", effective from 2000-01-01. It is validated like any
formula (schema, unknown variables, dry run on the samples) — an invalid default fails the
migration. An existing platform version of the key is never overwritten. H-11's own defaults are
in `numo9/inventory/eoq_formulas.py` (migration `inventory 0029`).

## Client formulas

Load the client's version with Settings → Formula Registry (new version → Verify → save → another
person approves) or `manage.py load_formula <yaml> --author … --approver … [--practice …]`. Keep a
compliance-style fixture with the client's worked example and an `xfail(strict=True)` test until
the material arrives, as `tests/test_inventory_eoq_client_example.py` does
([checklist](../specs/eoq-client-formula.md)).
