"use client";

/** Client entries of the price scenario pages (H-12-T12, T13): the list with the selection of up
 * to three scenarios to compare, and the editor with its apply step. */
import { Button, Checkbox } from "@numo9/ui";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import { ApplyStep } from "./ApplyStep";
import { pc } from "./pricingMessages";
import { MAX_COMPARE } from "./ScenarioCompare";
import { ScenarioEditor } from "./ScenarioEditor";
import { ScenarioList } from "./ScenarioList";

export function ScenarioListPage({
  org,
  preselected = [],
}: Readonly<{ org: string; preselected?: string[] }>) {
  const fm = useFormatMessage();
  const router = useRouter();
  const [chosen, setChosen] = useState<string[]>(preselected.slice(0, MAX_COMPARE));
  const full = chosen.length >= MAX_COMPARE;
  return (
    <ScenarioList
      org={org}
      selection={{
        header: <span className="sr-only">{fm(pc.selectHeader)}</span>,
        cell: (scenario) => {
          const on = chosen.includes(scenario.id);
          return (
            <Checkbox
              aria-label={fm(pc.select, { name: scenario.name })}
              aria-describedby={full && !on ? "compare-max" : undefined}
              checked={on}
              disabled={full && !on}
              onCheckedChange={(next) =>
                setChosen((all) =>
                  next === true ? [...all, scenario.id] : all.filter((id) => id !== scenario.id),
                )
              }
            />
          );
        },
        bar: (
          <div className="flex flex-wrap items-center gap-3" data-compare-bar="">
            <Button
              variant="secondary"
              disabled={chosen.length < 2}
              onClick={() =>
                router.push(`/o/${org}/inventory/pricing/scenarios/compare?ids=${chosen.join(",")}`)
              }
            >
              {fm(pc.compareButton, { count: chosen.length })}
            </Button>
            <p id="compare-max" className="text-xs text-fg-muted">
              {fm(full ? pc.maxReached : pc.chooseTwo)}
            </p>
          </div>
        ),
      }}
    />
  );
}

export function ScenarioEditorWithApply({
  org,
  id,
  apply = false,
}: Readonly<{ org: string; id: string; apply?: boolean }>) {
  return (
    <ScenarioEditor
      org={org}
      id={id}
      applyStep={(scenario, onApplied) => (
        <ApplyStep org={org} scenario={scenario} onApplied={onApplied} defaultOpen={apply} />
      )}
    />
  );
}
