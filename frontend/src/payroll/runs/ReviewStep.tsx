"use client";

/**
 * Step 3 of the pay-run wizard — review (wireframe n02-442): the per-employee breakdown with the
 * maxima badges and "Explain this deduction" on every computed amount (N-04-T26 / T25).
 */
import { Button } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { ReviewBreakdown } from "./ReviewBreakdown";
import { vm } from "./reviewMessages";
import { runGridApi, type PayRunSummary, type RunGrid } from "./runApi";

export function ReviewStep({
  org,
  run,
  onBack,
}: Readonly<{
  org: string;
  run: PayRunSummary;
  onBack: () => void;
}>) {
  const fm = useFormatMessage();
  const [grid, setGrid] = useState<RunGrid | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    const answer = await runGridApi.get(org, run.id);
    if (answer.status === 200) setGrid(answer.body);
    else setFailed(true);
  }, [org, run.id]);

  useEffect(() => {
    void load();
  }, [load]);

  if (failed) {
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {fm(vm.unavailable)}
      </p>
    );
  }
  if (!grid) {
    return (
      <p role="status" className="text-sm text-fg-muted">
        {fm(vm.loading)}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-6" data-review-step="">
      <ReviewBreakdown org={org} runId={run.id} lines={grid.lines} />
      <div className="flex flex-wrap justify-between gap-2">
        {grid.run.editable ? (
          <Button variant="secondary" onClick={onBack}>
            {fm(vm.back)}
          </Button>
        ) : (
          <span />
        )}
      </div>
    </div>
  );
}
