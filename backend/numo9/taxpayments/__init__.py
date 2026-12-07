"""Tax payments (G-09): pay or record every tax amount owing from Numo9.

Providers are reached **only** through ``numo9.taxproviders.interface`` (ADR-0017, P-06-T17
import-linter contract in pyproject.toml): never an adapter, the registry, the gateway or the
provider models directly, so swapping providers changes nothing here.
"""
