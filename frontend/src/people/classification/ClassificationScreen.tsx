"use client";

import { Button } from "@numo9/ui";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { workerUrl } from "../api";
import { classificationApi, type Assessment, type GuidanceAnswer, type History } from "./api";
import { cqm } from "./messages";
import { Questionnaire } from "./Questionnaire";

type Load = "loading" | "ready" | "error";

/**
 * The classification page of a worker (N-11-T09), `/o/:org/people/employees/:id/classification`:
 * the open draft's questionnaire, or the start panel (the disclaimer and what the questionnaire
 * asks) when there is none.
 */
export function ClassificationScreen({ org, workerId }: { org: string; workerId: string }) {
  const fm = useFormatMessage();
  const [state, setState] = useState<Load>("loading");
  const [history, setHistory] = useState<History | null>(null);
  const [intro, setIntro] = useState<GuidanceAnswer | null>(null);
  const [assessment, setAssessment] = useState<Assessment | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [starting, setStarting] = useState(false);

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
        <h1 className="text-2xl font-semibold text-fg">{fm(cqm.title, { name })}</h1>
        <a className="text-sm text-fg-accent-strong underline" href={workerUrl(org, workerId)}>
          {fm(cqm.back)}
        </a>
      </header>
      {assessment ? (
        <Questionnaire org={org} assessment={assessment} onChange={setAssessment} />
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
            {fm(cqm.start)}
          </Button>
        </section>
      )}
    </div>
  );
}
