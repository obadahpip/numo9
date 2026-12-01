"use client";

/**
 * What goes under the Schedule tab's tiles (FN-02-T16…T18): the recalculation buttons and their
 * dialogs, the what-if slider (its "Make it a plan" opens the extra-payment dialog pre-filled)
 * and the principal vs interest chart.
 */
import { useState } from "react";

import type { Schedule } from "./schedule/api";
import { PrincipalInterestChart } from "./schedule/PrincipalInterestChart";
import { ScheduleActions, canRecalculate, type ExtraPlan } from "./schedule/ScheduleActions";
import { WhatIfSlider } from "./schedule/WhatIfSlider";

export function ScheduleExtras({
  org,
  schedule,
  reload,
}: {
  org: string;
  schedule: Schedule;
  reload: () => void;
}) {
  const [plan, setPlan] = useState<ExtraPlan | null>(null);
  return (
    <>
      <ScheduleActions
        org={org}
        schedule={schedule}
        onSaved={reload}
        plan={plan}
        onPlanHandled={() => setPlan(null)}
      />
      {schedule.kind === "periodic" ? (
        <WhatIfSlider
          key={schedule.version?.version ?? 0}
          org={org}
          id={schedule.loan.id}
          currency={schedule.currency}
          onPlan={canRecalculate(schedule) ? setPlan : null}
        />
      ) : null}
      {schedule.lines.length ? (
        <PrincipalInterestChart lines={schedule.lines} currency={schedule.currency} />
      ) : null}
    </>
  );
}
