"""The markdown scenario of Movement & cover (H-12-T09): the provider H-10-T06 left as a seam.

``ScenarioMarkdown.create_scenario(organisation, picks, user)`` makes a **draft price scenario**
(``price_scenarios.create_scenario``, source ``markdown``) holding the picked items — once each,
whatever their locations — named "Markdown <date>", with the Numo9 default markdown of **−20 %**
rounded to end in .99, elasticity 0 (units unchanged until the user sets one), the last 90 days as
baseline and the organisation's default price list; projected at once. Nothing is applied: the
answer is ``{"id", "href", "lines"}`` and the screen opens the scenario editor, where the change,
elasticity and rounding are edited before any apply step. ``InventoryConfig.ready`` installs it
with ``analytics_actions.set_markdown_provider``.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from .analytics_actions import Pick
from .pricing_models import ChangeType, Rounding, ScenarioSource

#: Numo9 default markdown (editable in the scenario before anything is applied).
DEFAULT_MARKDOWN = Decimal("-20")


def scenario_href(organisation: Any, scenario: Any) -> str:
    return f"/o/{organisation.public_id}/inventory/pricing/scenarios/{scenario.public_id}"


class ScenarioMarkdown:
    """Markdown scenarios backed by price scenarios (module docstring)."""

    available = True

    def create_scenario(self, organisation: Any, picks: list[Pick], user: Any) -> dict[str, Any]:
        from numo9.contacts.models import organisation_today
        from numo9.tenancy.context import org_context

        from .price_scenarios import create_scenario

        today = organisation_today(organisation)
        with org_context(organisation):
            scenario = create_scenario(
                organisation,
                name=_("Markdown %(date)s") % {"date": today.isoformat()},
                item_ids=[pick.item_id for pick in picks],
                user=user,
                change_type=ChangeType.PERCENT,
                change_value=DEFAULT_MARKDOWN,
                rounding=Rounding.END_99,
                source=ScenarioSource.MARKDOWN,
                today=today,
            )
            lines = scenario.lines.count()
        return {
            "id": str(scenario.public_id),
            "href": scenario_href(organisation, scenario),
            "lines": lines,
        }
