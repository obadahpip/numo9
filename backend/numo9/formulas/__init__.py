"""Formula Registry (H-11, ADR-0014) — see ``numo9.formulas.models`` (versions),
``numo9.formulas.evaluator`` (the safe evaluator) and ``numo9.formulas.services`` (resolve and
evaluate a key for an organisation).

``numo9.formulas.evaluate(expression, inputs)`` is the pure evaluator (no database).
"""

from .evaluator import FormulaError, evaluate

__all__ = ["FormulaError", "evaluate"]
