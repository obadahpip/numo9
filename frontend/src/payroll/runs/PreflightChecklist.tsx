"use client";

/**
 * The pre-flight checklist of wizard step 1 (N-02-T06 / T15, wireframe n02-440 marker 4–5): every
 * check from `GET /payroll/runs/<id>/preflight`, blocking ones first — "Fix before continuing"
 * (✕), "Worth a look" (!) and "Passed" (✓), each in words beside its icon (never colour alone) —
 * with its message and fix link (the record's screen, which returns here through `?return=`).
 * The checks run again each time the step opens and on "Run the checks again".
 */
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { pfm } from "./periodMessages";
import { payRunsApi, type Preflight, type PreflightCheck, type Severity } from "./runApi";

/** Decorative "go" arrow after a fix link's words. */
const ARROW = "\u203a";
const ICONS: Record<Severity, string> = { fix: "✕", check: "!", passed: "✓" };
const TONE: Record<Severity, string> = {
  fix: "text-fg-danger",
  check: "text-fg-warning",
  passed: "text-fg-success",
};

function rule(check: PreflightCheck): string {
  return check.code.replace(/^payroll\.preflight\./, "");
}

export function PreflightChecklist({
  org,
  runId,
  onResult,
}: Readonly<{ org: string; runId: string; onResult?: (result: Preflight | null) => void }>) {
  const fm = useFormatMessage();
  const id = useId();
  const [result, setResult] = useState<Preflight | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");

  const load = useCallback(async () => {
    setState("loading");
    onResult?.(null);
    const answer = await payRunsApi.preflight(org, runId);
    if (answer.status === 200 && Array.isArray(answer.body?.checks)) {
      setResult(answer.body);
      setState("ready");
      onResult?.(answer.body);
    } else {
      setState("error");
    }
  }, [org, runId, onResult]);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <section
      aria-labelledby={`${id}-title`}
      aria-busy={state === "loading"}
      data-preflight=""
      className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id={`${id}-title`} className="text-base font-semibold text-fg">
          {fm(pfm.checksTitle)}
        </h2>
        <button
          type="button"
          onClick={() => void load()}
          className="min-h-11 rounded-md border border-border px-3 text-sm text-fg"
        >
          {fm(pfm.rerun)}
        </button>
      </div>
      <p className="text-sm text-fg-muted">{fm(pfm.checksIntro)}</p>
      {state === "loading" ? (
        <p role="status" className="text-sm text-fg-muted">
          {fm(pfm.checksLoading)}
        </p>
      ) : null}
      {state === "error" ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(pfm.checksFailed)}
        </p>
      ) : null}
      {state === "ready" && result ? (
        <>
          <p role="status" className="text-sm font-medium text-fg">
            {fm(pfm.counts, { blocking: result.blocking, warnings: result.warnings })}
          </p>
          <ul className="flex flex-col gap-2">
            {result.checks.map((check, index) => {
              const link = fm(pfm.fixLink, { code: rule(check) });
              return (
                <li
                  key={`${check.code}-${check.worker?.id ?? index}`}
                  data-check={rule(check)}
                  data-severity={check.severity}
                  className="flex flex-col gap-1 rounded-md border border-border p-3 text-sm"
                >
                  <span className={`font-semibold ${TONE[check.severity]}`}>
                    <span aria-hidden="true">{ICONS[check.severity]} </span>
                    {fm(pfm.severity, { severity: check.severity })}
                  </span>
                  <span className="text-fg">{check.message}</span>
                  {check.severity !== "passed" && check.fix_url ? (
                    <Link
                      href={check.fix_url}
                      className="inline-flex gap-1 self-start text-fg-link underline"
                      aria-label={
                        check.worker
                          ? fm(pfm.fixLinkFor, { link, worker: check.worker.name })
                          : undefined
                      }
                    >
                      {link}
                      <span aria-hidden="true">{ARROW}</span>
                    </Link>
                  ) : null}
                </li>
              );
            })}
          </ul>
          <p className="text-sm text-fg-muted">{fm(pfm.checksAgain)}</p>
        </>
      ) : null}
    </section>
  );
}
