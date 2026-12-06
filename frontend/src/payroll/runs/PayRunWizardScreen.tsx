"use client";

/**
 * Pay-run wizard, steps 4–5 (N-02-T18), `/o/:org/payroll/runs/:id`: the stepper, the step the
 * run's status belongs to — Approve for a submitted run, Post & pay for an approved, posted, paid
 * or voided one — and the persistent summary rail. Steps 1–3 (period and pre-flight, hours and
 * earnings, review: N-02-T15…T17) aren't built yet: a draft or calculated run says so.
 */
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { ApproveStep } from "./ApproveStep";
import { formatPeriod } from "./format";
import { rm } from "./messages";
import { PostStep } from "./PostStep";
import { RunStepper } from "./RunStepper";
import { payRunApi, stepOf, type PayRunSummary } from "./runApi";
import { SummaryRail } from "./SummaryRail";

export function PayRunWizardScreen({ org, id }: Readonly<{ org: string; id: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const [run, setRun] = useState<PayRunSummary | null>(null);
  const [failed, setFailed] = useState(false);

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
  const step = stepOf(run.status);
  return (
    <div className="flex flex-col gap-4 p-6">
      <h1 className="text-2xl font-semibold text-fg">
        {fm(rm.title, {
          number: run.number,
          period: formatPeriod(locale, run.period_start, run.period_end),
        })}
      </h1>
      <RunStepper current={step} />
      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <div>
          {step === 4 && <ApproveStep org={org} run={run} onChange={setRun} />}
          {step === 5 && <PostStep org={org} run={run} onChange={setRun} />}
          {step < 4 && (
            <p className="text-sm text-fg-muted">
              {fm(rm.earlierSteps, { status: run.status_label.toLowerCase() })}
            </p>
          )}
        </div>
        <SummaryRail run={run} />
      </div>
    </div>
  );
}
