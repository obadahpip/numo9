"""KPI groups and KPI specs: how a deliverable adds KPIs (H-13; FN-05 adds the ``finance`` group).

A **group** (``KpiGroup``) is one dashboard of KPIs: ``code`` (``inventory``, ``finance``), a
``label``, the **feature key** that gates it (402 without the product, checked at run time by the
APIs, the K-05 widget and the K-06 section), its ``sections`` in display order (code, label) and an
optional extra ``permission`` a person needs on top of ``reports.kpis.view``.

A **KPI** is declared as a ``KpiSpec`` and stored as a ``KpiDefinition`` row (platform data):
``key`` (``kpi.<group>.<name>``), group and section, name and description (English source text;
the APIs translate them with ``gettext``, so declare them with ``gettext_noop``/``_lazy`` for
``makemessages``), the Formula Registry key of its formula (a default formula is registered with
``numo9.formulas.seeding``), the **bindings** of the formula's inputs to data sources of the fixed
catalogue (``numo9.kpis.sources``), the display unit and decimals, and the direction (higher or
lower is better).

How FN-05 registers its finance KPIs::

    # numo9/finance/kpis.py
    from numo9.formulas.seeding import DefaultFormula
    from numo9.kpis.registry import KpiGroup, KpiSpec, declare_group, declare_kpis
    from numo9.kpis.sources import KpiDataSource, register_source

    FINANCE = declare_group(KpiGroup("finance", _("Finance"), "finance.kpis.read",
                                     (("liquidity", _("Liquidity")), ("leverage", _("Leverage")))))
    register_source(KpiDataSource("current_assets", _("Current assets"), …, "CAD", resolver))
    CURRENT_RATIO_FORMULA = DefaultFormula(key="kpi.finance.current_ratio", …)
    CURRENT_RATIO = KpiSpec("kpi.finance.current_ratio", "finance", "liquidity", "Current ratio",
                            "…", formula_key=CURRENT_RATIO_FORMULA.key,
                            bindings={"CA": "current_assets", "CL": "current_liabilities"},
                            unit="ratio", decimals=2, direction="higher_better")
    declare_kpis(CURRENT_RATIO)   # re-seeded after every migrate / flush

    # in FinanceConfig.ready(): import numo9.finance.kpis and call
    #   numo9.formulas.seeding.declare(CURRENT_RATIO_FORMULA)
    # plus a data migration: [formula seed_operation(...), numo9.kpis.registry.seed_operation(...)]

``seed`` is idempotent: it creates a missing definition and refreshes a Numo9 default's display
fields; it never deletes a row.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from django.db import migrations
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

UNITS = ("percent", "ratio", "days", "units", "currency")
DIRECTIONS = ("higher_better", "lower_better")


class KpiRegistryError(LookupError):
    """An unknown group, or a spec that doesn't fit the catalogue."""


@dataclass(frozen=True)
class KpiGroup:
    code: str
    label: Promise | str
    feature: str
    sections: tuple[tuple[str, Promise | str], ...]
    permission: str | None = None

    def section_codes(self) -> list[str]:
        return [code for code, _label in self.sections]


@dataclass(frozen=True)
class KpiSpec:
    key: str
    group: str
    section: str
    name: str
    description: str
    formula_key: str
    bindings: dict[str, str] = field(default_factory=dict)
    unit: str = "ratio"
    decimals: int = 2
    direction: str = "higher_better"
    position: int = 0


#: Every declared group and KPI spec.
GROUPS: dict[str, KpiGroup] = {}
SPECS: dict[str, KpiSpec] = {}

INVENTORY = "inventory"


def declare_group(group: KpiGroup) -> KpiGroup:
    GROUPS[group.code] = group
    return group


def get_group(code: str) -> KpiGroup:
    try:
        return GROUPS[code]
    except KeyError:
        raise KpiRegistryError(f"Unknown KPI group {code!r}.") from None


def check_spec(spec: KpiSpec) -> None:
    """A spec must name a declared group and section, known data sources, a unit and direction."""
    from .sources import SOURCES

    group = get_group(spec.group)
    problems = []
    if spec.section not in group.section_codes():
        problems.append(f"section {spec.section!r} is not a section of group {spec.group!r}")
    if not spec.key.startswith(f"kpi.{spec.group}."):
        problems.append(f"key must start with kpi.{spec.group}.")
    unknown = sorted(code for code in spec.bindings.values() if code not in SOURCES)
    if unknown:
        problems.append(f"unknown data sources {', '.join(unknown)}")
    if spec.unit not in UNITS:
        problems.append(f"unit must be one of {', '.join(UNITS)}")
    if spec.direction not in DIRECTIONS:
        problems.append(f"direction must be one of {', '.join(DIRECTIONS)}")
    if not 0 <= spec.decimals <= 4:
        problems.append("decimals must be 0 to 4")
    if problems:
        raise KpiRegistryError(f"KPI {spec.key}: " + "; ".join(problems))


def declare_kpis(*specs: KpiSpec) -> None:
    """Register specs to be (re-)seeded after every migrate / flush."""
    for spec in specs:
        check_spec(spec)
        SPECS[spec.key] = spec


def seed(apps: Any, specs: Iterable[KpiSpec]) -> list[str]:
    """Create or refresh the ``KpiDefinition`` of every spec; the keys created. Works with
    migration (historical) models."""
    Definition = apps.get_model("kpis", "KpiDefinition")
    created: list[str] = []
    for spec in specs:
        fields = {
            "group": spec.group,
            "section": spec.section,
            "position": spec.position,
            "name": spec.name,
            "description": spec.description,
            "formula_key": spec.formula_key,
            "bindings": dict(spec.bindings),
            "unit": spec.unit,
            "decimals": spec.decimals,
            "direction": spec.direction,
        }
        row = Definition.objects.filter(key=spec.key).first()
        if row is None:
            Definition.objects.create(key=spec.key, is_default=True, active=True, **fields)
            created.append(spec.key)
        elif row.is_default:
            changed = [name for name, value in fields.items() if getattr(row, name) != value]
            if changed:
                for name in changed:
                    setattr(row, name, fields[name])
                row.save(update_fields=[*changed, "updated_at"])
    return created


def seed_operation(*specs: KpiSpec) -> migrations.RunPython:
    """A data-migration operation seeding ``specs`` (reverse: removes their default rows that no
    threshold uses)."""

    def forward(apps: Any, schema_editor: Any) -> None:
        seed(apps, specs)

    def backward(apps: Any, schema_editor: Any) -> None:
        Definition = apps.get_model("kpis", "KpiDefinition")
        Definition.objects.filter(
            key__in=[s.key for s in specs], is_default=True, thresholds__isnull=True
        ).delete()

    return migrations.RunPython(forward, backward)


def seed_declared(apps: Any) -> list[str]:
    return seed(apps, list(SPECS.values()))


declare_group(
    KpiGroup(
        INVENTORY,
        _("Inventory"),
        "inventory.analytics.read",
        (
            ("profitability", _("Profitability")),
            ("efficiency", _("Efficiency")),
            ("risk", _("Risk")),
        ),
    )
)
