"use client";

import { Button, formatDate } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import { workerUrl } from "../api";
import { classificationApi, type Assessment, type GuidanceAnswer, type History } from "./api";
import { cdm, cqm } from "./messages";
import { DeterminationCard } from "./DeterminationCard";
import { HistoryTimeline } from "./HistoryTimeline";
import { Questionnaire } from "./Questionnaire";

type Load = "loading" | "ready" | "error";

/**
 * The classification page of a worker (N-11-T09 / T10),
 * `/o/:org/people/employees/:id/classification`: the open draft's questionnaire, then — on
 * "Review and decide" — the determination card; or the start panel (the disclaimer and what the
 * questionnaire asks; "Reassess" once a determination exists) when there is no draft; and the
 * history timeline of determinations with the treatment in force today.
 */
export function ClassificationScreen({ org, workerId }: { org: string; workerId: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [state, setState] = useState<Load>("loading");
  const [history, setHistory] = useState<History | null>(null);
  const [intro, setIntro] = useState<GuidanceAnswer | null>(null);
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [starting, setStarting] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    setState("loading");
    const found = await classificationApi.history(org, workerId);
    if (found.status !== 200) {
      setState("error");
      return;
    }
    setHistory(found.body);
    if (found.body.draft) {
      const draft = await classificationApi.get(org, found.body.draft.id);
      if (draft.status !== 200) {
        setState("error");
        return;
      }
      setAssessment(draft.body);
    } else {
      setAssessment(null);
      const guidance = await classificationApi.guidance(org, workerId);
      if (guidance.status === 200) setIntro(guidance.body);
    }
    setState("ready");
  }, [org, workerId]);

  useEffect(() => {
    void load();
  }, [load, attempt]);

  const start = async () => {
    setStarting(true);
    const result = await classificationApi.start(org, workerId);
    setStarting(false);
    if (result.status === 200 || result.status === 201) setAssessment(result.body);
    else setState("error");
  };

  const determined = (next: Assessment) => {
    const detail = next.determination_detail;
    setDeciding(false);
    if (detail)
      setNotice(
        fm(cdm.done, {
          outcome: fm(cdm.outcome, { outcome: detail.determination }),
          date: formatDate(detail.effective_from, { locale }),
        }),
      );
    setAttempt((n) => n + 1);
  };

  if (state === "loading") return <p role="status">{fm(cqm.loading)}</p>;
  if (state === "error" || !history)
    return (
      <div role="alert" className="flex flex-col items-start gap-3">
        <p>{fm(cqm.failed)}</p>
        <Button size="sm" variant="secondary" onClick={() => setAttempt((n) => n + 1)}>
          {fm(cqm.retry)}
        </Button>
      </div>
    );

  const name = history.worker.name;
  const count =
    intro?.questionnaire?.factors.reduce((sum, factor) => sum + factor.questions.length, 0) ?? 0;
  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(cqm.title, { name })}</h1>
        <a className="text-sm text-fg-accent-strong underline" href={workerUrl(org, workerId)}>
          {fm(cqm.back)}
        </a>
      </header>
      <p role="status" aria-live="polite" className="text-sm text-fg">
        {notice}
      </p>
      {assessment ? (
        <>
          <Questionnaire
            org={org}
            assessment={assessment}
            onChange={setAssessment}
            onReview={() => setDeciding(true)}
          />
          {deciding ? (
            <DeterminationCard
              org={org}
              assessment={assessment}
              today={history.today}
              onCancel={() => setDeciding(false)}
              onDetermined={determined}
            />
          ) : null}
        </>
      ) : (
        <section className="flex flex-col items-start gap-3">
          <p
            role="note"
            aria-label={fm(cqm.disclaimer)}
            className="rounded-md border border-border-strong bg-surface-muted p-3 text-sm text-fg"
          >
            {history.guidance.disclaimer}
          </p>
          <p className="text-sm text-fg">{fm(cqm.startIntro, { count, name })}</p>
          <Button variant="primary" onClick={() => void start()} disabled={starting}>
            {history.determinations.length ? fm(cdm.reassess) : fm(cqm.start)}
          </Button>
        </section>
      )}
      <HistoryTimeline history={history} />
    </div>
  );
}
