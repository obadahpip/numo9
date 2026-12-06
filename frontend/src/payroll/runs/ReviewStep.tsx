"use client";

/**
 * Step 3 of the pay-run wizard — review (N-02-T17, wireframe n02-442): when and with which
 * payroll tables the run was calculated, the inline stale banner with Recalculate (never a modal),
 * the variance panel (net pay vs the last run, ±15 %, new and leaving employees), the
 * per-employee breakdown with maxima badges and "Explain this deduction" on every computed amount
 * (N-04-T25/T26), and "Submit for approval" — off with its reason while the run is out of date,
 * not calculated, or the user may not prepare runs. Submitting moves the run to Submitted (the
 * approvers are notified by the server) and the wizard opens step 4. The summary rail gets the
 * deductions by kind and the tables used (`onRail`).
 */
import { Button } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { xm } from "./explainMessages";
import { formatDay } from "./format";
import { breakdownOf, ReviewBreakdown } from "./ReviewBreakdown";
import { vm } from "./reviewMessages";
import {
  isSummary,
  payRunsApi,
  refusalMessage,
  runGridApi,
  type PayRunSummary,
  type RunGrid,
} from "./runApi";
import type { RailDetail } from "./SummaryRail";
import { VariancePanel } from "./VariancePanel";

/** The deductions of the rail by kind, from the grid (amounts as text). */
export function railDetails(fm: ReturnType<typeof useFormatMessage>, grid: RunGrid): RailDetail[] {
  const sums = { pension: 0, premiums: 0, tax: 0, other: 0 };
  for (const line of grid.lines) {
    const f = breakdownOf(line);
    sums.pension += f.pension;
    sums.premiums += f.premiums;
    sums.tax += f.tax;
    sums.other += f.other;
  }
  const text = (cents: number) => (cents / 100).toFixed(2);
  const rows: RailDetail[] = [
    { label: fm(vm.railPension), amount: text(sums.pension) },
    { label: fm(vm.railPremiums), amount: text(sums.premiums) },
    { label: fm(vm.railTax), amount: text(sums.tax) },
  ];
  if (sums.other) rows.push({ label: fm(vm.railOther), amount: text(sums.other) });
  return rows;
}

export function ReviewStep({
  org,
  run,
  onBack,
  onChange,
  onRail,
}: Readonly<{
  org: string;
  run: PayRunSummary;
  onBack: () => void;
  onChange: (run: PayRunSummary) => void;
  onRail?: (details: RailDetail[] | null, tables: string | null) => void;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [grid, setGrid] = useState<RunGrid | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState<"" | "calculate" | "submit">("");
  const [error, setError] = useState("");
  const [said, setSaid] = useState("");

  const editions = [...new Set((run.computed_with?.editions ?? []).map((e) => e.name))].join(", ");

  const load = useCallback(async () => {
    const answer = await runGridApi.review(org, run.id);
    if (answer.status === 200) setGrid(answer.body);
    else setFailed(true);
  }, [org, run.id]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (!onRail) return;
    onRail(
      grid ? railDetails(fm, grid) : null,
      editions ? fm(xm.editionOf, { edition: editions }) : null,
    );
    return () => onRail(null, null);
  }, [grid, editions, fm, onRail]);

  const stale = run.stale || Boolean(grid?.run.stale);
  const blocked = !run.can.prepare
    ? fm(vm.blockedPermission)
    : run.status !== "calculated"
      ? fm(vm.blockedStatus)
      : stale
        ? fm(vm.blockedStale)
        : "";

  const recalculate = async () => {
    setBusy("calculate");
    setError("");
    setSaid("");
    const answer = await payRunsApi.action(org, run.id, "calculate");
    setBusy("");
    if (answer.status === 200 && isSummary(answer.body)) {
      onChange(answer.body);
      await load();
    } else if (answer.status === 202) setSaid(fm(vm.calculatingInBackground));
    else setError(refusalMessage(answer.body) || fm(vm.unavailable));
  };

  const submit = async () => {
    setBusy("submit");
    setError("");
    const answer = await payRunsApi.action(org, run.id, "submit");
    setBusy("");
    if (answer.status === 200 && isSummary(answer.body)) onChange(answer.body);
    else setError(refusalMessage(answer.body) || fm(vm.notSubmitted));
  };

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
  const calculatedAt = run.computed_with?.calculated_at;
  const missing = run.computed_with?.missing ?? [];
  return (
    <div className="flex flex-col gap-6" data-review-step="">
      <div className="flex flex-col gap-1">
        <h2 className="text-lg font-semibold text-fg">{fm(vm.stepTitle)}</h2>
        {calculatedAt ? (
          <p className="text-sm text-fg-muted" data-calculated-stamp="">
            {fm(vm.calculatedStamp, {
              when: new Intl.DateTimeFormat(locale, {
                dateStyle: "medium",
                timeStyle: "short",
              }).format(new Date(calculatedAt)),
              editions: editions || formatDay(locale, run.pay_date),
            })}
          </p>
        ) : null}
        {missing.length > 0 ? (
          <p role="alert" className="text-sm font-medium text-fg-danger">
            {fm(vm.missingTables, { provinces: missing.join(", ") })}
          </p>
        ) : null}
      </div>
      {stale ? (
        <div
          role="status"
          data-stale-banner=""
          className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-surface-warning-subtle p-3 text-sm font-medium text-fg-warning"
        >
          <span>{fm(vm.stale)}</span>
          {run.can.prepare && grid.run.editable ? (
            <Button size="sm" disabled={busy !== ""} onClick={() => void recalculate()}>
              {busy === "calculate" ? fm(vm.calculating) : fm(vm.recalculate)}
            </Button>
          ) : null}
        </div>
      ) : null}
      {grid.review ? (
        <VariancePanel review={grid.review} lines={grid.lines} totals={grid.totals} />
      ) : null}
      <ReviewBreakdown org={org} runId={run.id} lines={grid.lines} />
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      {said ? (
        <p role="status" className="text-sm text-fg">
          {said}
        </p>
      ) : null}
      <div className="flex flex-wrap items-start justify-between gap-2">
        {grid.run.editable ? (
          <Button variant="secondary" onClick={onBack}>
            {fm(vm.back)}
          </Button>
        ) : (
          <span />
        )}
        <div className="flex flex-col items-end gap-1">
          <Button
            variant="primary"
            disabled={Boolean(blocked) || busy !== ""}
            aria-describedby={`${id}-submit-why`}
            onClick={() => void submit()}
          >
            {busy === "submit" ? fm(vm.submitting) : fm(vm.submit)}
          </Button>
          <p id={`${id}-submit-why`} className="text-sm text-fg-muted" data-submit-reason="">
            {blocked || fm(vm.submitHint)}
          </p>
        </div>
      </div>
    </div>
  );
}
