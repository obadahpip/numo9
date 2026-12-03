"""The server formula engine (L-01-T04, ADR-0013).

Implements ``docs/architecture/sheets-formula-language.md`` — the same spec as the browser engine
(``frontend/src/sheets/engine``); both pass ``backend/tests/fixtures/sheets/formula_vectors.json``.

- ``values`` — value types, coercion, comparison, 15-digit normalisation, number → text;
- ``parser`` — tokenizer and Pratt parser to an AST;
- ``evaluator`` — evaluates an AST against cell values;
- ``functions`` — the function registry;
- ``workbook`` — dependency graph, ``#CIRC`` cycles with their cell path, recalculation.
"""

from .workbook import recalculate

__all__ = ["recalculate"]
