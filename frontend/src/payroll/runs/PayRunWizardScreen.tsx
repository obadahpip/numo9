"use client";

/**
 * Pay-run wizard, `/o/:org/payroll/runs/:id`: the stepper, the step the run's status belongs to —
 * Period & pre-flight for a draft (N-02-T15), Approve for a submitted run, Post & pay for an
 * approved, posted, paid or voided one (N-02-T18) — and the persistent summary rail. A draft or
 * calculated run may go back to earlier steps (`?step=1`); step 2 is hours & earnings (N-02-T16,
 * `?worker=` focuses an employee's row, with the "Statutory holidays in this period" panel under it,
 * N-13-T11), step 3 the review of a calculated run (N-02-T17: variance panel, per-employee breakdown
 * with maxima badges and "Explain this deduction" — N-04-T25/T26 —, submit for approval; the rail
 * then shows the deductions by kind and the tables used).
 */
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { StatHolidayPanel } from "@/holidays/StatHolidayPanel";
import { useFormatMessage } from "@/i18n";
import { WatchHow } from "@/training/WatchHow";

import { ApproveStep } from "./ApproveStep";
import { formatPeriod } from "./format";
import { HoursStep } from "./HoursStep";
import { rm } from "./messages";
import { PeriodStep } from "./PeriodStep";
import { PostStep } from "./PostStep";
import { ReviewStep } from "./ReviewStep";
import { RunStepper } from "./RunStepper";
import { payRunApi, stepOf, type PayRunSummary } from "./runApi";
import { SummaryRail, type RailDetail } from "./SummaryRail";

/** The step to open: the one asked for (`?step=`) when the run's status allows it, else its own. */
export function openingStep(status: PayRunSummary["status"], asked?: number): number {
  const own = stepOf(status);
  // A draft may open hours & earnings; a calculated run may go back to steps 1–2.
  const reachable = status === "draft" ? 2 : status === "calculated" ? 3 : 0;
  return asked && asked >= 1 && asked <= reachable ? asked : own;
}

export function PayRunWizardScreen({
  org,
  id,
  initialStep,
  focusWorker,
}: Readonly<{ org: string; id: string; initialStep?: number; focusWorker?: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const [run, setRun] = useState<PayRunSummary | null>(null);
  const [failed, setFailed] = useState(false);
  const [asked, setAsked] = useState<number | undefined>(initialStep);
  const [rail, setRail] = useState<{ details: RailDetail[] | null; tables: string | null }>({
    details: null,
    tables: null,
  });
  const onRail = useCallback(
    (details: RailDetail[] | null, tables: string | null) => setRail({ details, tables }),
    [],
  );

  const load = useCallback(async () => {
    const answer = await payRunApi.get(org, id);
    if (answer.status === 200) setRun(answer.body);
    else setFailed(true);
  }, [org, id]);

  useEffect(() => {
    void load();
  }, [load]);

  if (failed) {
    return (
      <p role="alert" className="p-6 text-sm text-fg-danger">
        {fm(rm.unavailable)}
      </p>
    );
  }
  if (!run) {
    return (
      <p role="status" className="p-6 text-sm text-fg-muted">
        {fm(rm.loading)}
      </p>
    );
  }
  const step = openingStep(run.status, asked);
  const goTo = (next: number) => {
    setAsked(next);
    const url = new URL(window.location.href);
    url.searchParams.set("step", String(next));
    window.history.replaceState(null, "", url.toString());
  };
  return (
    <div className="flex flex-col gap-4 p-6">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">
        {fm(rm.title, {
          number: run.number,
          period: formatPeriod(locale, run.period_start, run.period_end),
        })}
      </h1>
      <WatchHow topic="payRun" />
      <RunStepper current={step} />
      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <div>
          {step === 1 && <PeriodStep org={org} run={run} onNext={() => goTo(2)} />}
          {step === 4 && <ApproveStep org={org} run={run} onChange={setRun} />}
          {step === 5 && <PostStep org={org} run={run} onChange={setRun} />}
          {step === 2 && (
            <HoursStep
              org={org}
              run={run}
              onChange={setRun}
              onBack={() => goTo(1)}
              onNext={() => goTo(3)}
              focusWorker={focusWorker}
            />
          )}
          {step === 2 && (
            <StatHolidayPanel
              key={`${run.status}:${String(run.stale)}`}
              org={org}
              runId={run.id}
              onChanged={() => void load()}
            />
          )}
          {step === 3 && (
            <ReviewStep
              org={org}
              run={run}
              onBack={() => goTo(2)}
              onChange={setRun}
              onRail={onRail}
            />
          )}
        </div>
        <SummaryRail
          run={run}
          details={step === 3 ? rail.details : null}
          tables={step === 3 ? rail.tables : null}
        />
      </div>
    </div>
  );
}
