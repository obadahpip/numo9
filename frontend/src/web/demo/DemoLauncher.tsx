"use client";

import { useEffect, useRef, useState } from "react";

import { apiRequest } from "@/auth/client";
import { requestFailureMessage } from "@/auth/messages";
import { useFormatMessage } from "@/i18n";

import { trackEvent } from "../analytics";
import { WebIcon } from "../icons";
import { siteButton } from "../button";
import { demoMessages as m } from "./messages";

export const DEMO_URL = "/api/v1/demo";
/** How long each progress step is shown while the demo is created (visual pacing only). */
export const STEP_MS = 1500;

interface Opened {
  organisation: string;
  name: string;
}

type State =
  | { kind: "idle" }
  | { kind: "working"; step: number }
  | { kind: "ready"; name: string }
  | { kind: "error"; message: string; reference?: string };

/**
 * "Open the demo" (Q-01-T18): `POST /api/v1/demo` (U-07-T11 — anonymous visitors get a limited
 * demo session) with a three-step progress panel (announced politely; the steps pace the wait,
 * the request decides when it is done), then the demo organisation's home. A second click while
 * working does nothing. 429 (rate limit), offline and server errors say what to do, with a support
 * reference for server errors.
 */
export function DemoLauncher({
  navigate = (url: string) => window.location.assign(url),
}: {
  navigate?: (url: string) => void;
}) {
  const fm = useFormatMessage();
  const [state, setState] = useState<State>({ kind: "idle" });
  const timer = useRef<number | undefined>(undefined);
  const busy = useRef(false);

  useEffect(() => () => window.clearInterval(timer.current), []);

  const open = async () => {
    if (busy.current) return;
    busy.current = true;
    trackEvent("demo_started");
    setState({ kind: "working", step: 0 });
    timer.current = window.setInterval(() => {
      setState((current) =>
        current.kind === "working"
          ? { kind: "working", step: Math.min(current.step + 1, 2) }
          : current,
      );
    }, STEP_MS);
    const result = await apiRequest<Opened & { code?: string }>(DEMO_URL, { method: "POST" });
    window.clearInterval(timer.current);
    busy.current = false;
    if (result.status === 201 && result.body.organisation) {
      trackEvent("demo_created");
      setState({ kind: "ready", name: result.body.name });
      navigate(`/o/${result.body.organisation}/home`);
      return;
    }
    if (result.status === 429) {
      setState({ kind: "error", message: fm(m.tooMany) });
      return;
    }
    setState({
      kind: "error",
      message: `${fm(m.failed)} ${requestFailureMessage(fm, result.status, result.retryAfter)}`,
      reference: result.status >= 500 ? result.requestId : undefined,
    });
  };

  const steps = [m.stepCreate, m.stepData, m.stepOpen];
  const working = state.kind === "working" || state.kind === "ready";
  const step = state.kind === "working" ? state.step : state.kind === "ready" ? 3 : -1;

  return (
    <div>
      <button
        type="button"
        onClick={() => void open()}
        disabled={working}
        aria-disabled={working || undefined}
        data-cta="demo_open"
        className={`${siteButton()} disabled:opacity-70`}
      >
        {fm(m.open)}
      </button>
      <div aria-live="polite" className="mt-6 max-w-xl">
        {working ? (
          <div
            data-testid="demo-progress"
            className="n9-unmask rounded-web-card bg-web-paper p-6 shadow-elevation-2"
          >
            <p className="site-title text-xl">
              {state.kind === "ready" ? fm(m.ready, { name: state.name }) : fm(m.progressTitle)}
            </p>
            <ol className="mt-4 grid gap-3">
              {steps.map((label, i) => {
                const done = i < step;
                const current = i === step;
                return (
                  <li
                    key={label.id}
                    className={`flex items-center gap-3 ${done || current ? "" : "text-web-text-muted"}`}
                  >
                    <span
                      aria-hidden="true"
                      className={`inline-flex size-7 items-center justify-center rounded-full transition-colors duration-300 ${done ? "bg-web-sun text-web-text-on-sun" : current ? "inset-ring-2 inset-ring-web-text" : "inset-ring-2 inset-ring-web-rule"}`}
                    >
                      {done ? <WebIcon name="check" size={14} /> : null}
                    </span>
                    <span className={current ? "font-semibold" : undefined}>
                      {done ? fm(m.stepDone, { label: fm(label) }) : fm(label)}
                    </span>
                  </li>
                );
              })}
            </ol>
            <div
              className="mt-5 h-2.5 overflow-hidden rounded-full bg-tone-tint"
              aria-hidden="true"
            >
              <div
                className="h-full rounded-full bg-web-sun transition-[width] duration-500 motion-reduce:transition-none"
                style={{ width: `${Math.round(((step + 1) / 4) * 100)}%` }}
              />
            </div>
            <p className="mt-4 text-sm text-web-text-muted">{fm(m.usually)}</p>
          </div>
        ) : null}
        {state.kind === "error" ? (
          <div
            role="alert"
            className="rounded-web-card border-2 border-border-danger bg-surface-danger-subtle p-5 text-web-text"
          >
            <p className="font-semibold">{state.message}</p>
            {state.reference ? (
              <p className="mt-1 text-sm">{fm(m.reference, { id: state.reference })}</p>
            ) : null}
            <button
              type="button"
              onClick={() => void open()}
              className="mt-3 min-h-11 font-semibold underline"
            >
              {fm(m.retry)}
            </button>
          </div>
        ) : null}
      </div>
    </div>
  );
}
