# EOQ — loading the client's formula and worked example (H-11-T14)

Status: **awaiting client material** (Agreement 9.1(b): the client's EOQ equation and a worked
example). Until it arrives Numo9 uses its seeded default, `inventory.eoq` = `sqrt(2*D*S/H)`, labelled
"Numo9 default — replace with client formula", and the acceptance test
`backend/tests/test_inventory_eoq_client_example.py::test_client_worked_example_matches_the_approved_client_formula`
is reported as **XFAIL** ("awaiting client EOQ worked example") — never as a pass (strict xfail).

## Checklist when the material arrives

1. **Fill the fixture** `backend/tests/fixtures/inventory/eoq/client_example.yaml`:
   - `formula`: `key: inventory.eoq`, the client's `expression` (the safe expression language of
     [ADR-0014](../adr/0014-formula-registry.md): numbers, inputs, `+ - * / **`, `sqrt ln exp min max
     abs round ceil floor norm_ppf`), its `inputs` (name, label, unit, min, `exclusive_min`,
     sample), `output_unit`, `effective_from` (the first day it applies) and `source_note` naming
     the document;
   - `example`: the inputs and the client's own EOQ (`expected_eoq`, to the decimals printed),
     and, when the example shows it, the pack / MOQ and the suggested quantity;
   - `status: received`.
2. **Prove it** — run `pytest tests/test_inventory_eoq_client_example.py` with the xfail marker
   still on: it must **XPASS** (reported as a failure because the marker is strict — that is the
   proof the figures match). Then remove the `@pytest.mark.xfail` line: the test passes. A real
   failure means the formula or the example was keyed wrongly: fix the fixture, never the test.
3. **Load the formula** as a new approved version (author ≠ approver):

   ```bash
   python manage.py load_formula tests/fixtures/inventory/eoq/client_example.yaml \
       --author keyer@example.ca --approver reviewer@example.ca [--practice <public id>]
   ```

   Without `--practice` / `--organisation` it becomes the platform version for every
   organisation; with `--practice` only the practice's clients use it. Alternatively: Settings →
   Formula Registry → `inventory.eoq` → *New version*, *Check*, *Save draft*; another person
   *Approves*.
4. **Check** Inventory → Reorder: the banner reads "Using EOQ formula v2 — <owner>, approved
   <date>", the ⓘ explainer shows the client's expression and the draft POs' audit events record
   v2 (`inventory.reorder.drafted`).
5. Commit the fixture and the test change with the client's document reference.
