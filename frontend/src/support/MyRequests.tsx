"use client";

/**
 * My requests (T-05H-T06): the signed-in user's support requests, newest first, each with its
 * status as a timeline — Received → Acknowledged → In progress → Fix released → Closed. Statuses
 * come from the GitHub issue through the webhook; the list reloads when the tab regains focus
 * and with Refresh.
 */
import { Button, formatDate, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { listRequests, STATUSES, type SupportRequest } from "./api";
import { m } from "./messages";

export function StatusTimeline({ request }: { request: SupportRequest }) {
  const fm = useFormatMessage();
  const current = STATUSES.indexOf(request.status);
  return (
    <ol
      aria-label={fm(m.timeline, { number: request.number })}
      className="flex flex-wrap items-center gap-1 text-xs"
    >
      {STATUSES.map((step, index) => {
        const label = fm(m[step]);
        const done = index < current;
        const isCurrent = index === current;
        return (
          <li
            key={step}
            aria-current={isCurrent ? "step" : undefined}
            className={`rounded-full px-2 py-0.5 ${
              isCurrent
                ? "bg-surface-accent-subtle font-semibold text-fg-accent-strong"
                : done
                  ? "bg-surface-muted text-fg"
                  : "text-fg-muted"
            }`}
          >
            <span aria-hidden="true">{label}</span>
            <span className="sr-only">
              {isCurrent
                ? fm(m.stepCurrent, { step: label })
                : done
                  ? fm(m.stepDone, { step: label })
                  : label}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

export function MyRequests() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [items, setItems] = useState<SupportRequest[] | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    const result = await listRequests();
    if (result.status === 200) {
      setItems(result.body.requests);
      setFailed(false);
    } else setFailed(true);
  }, []);

  useEffect(() => {
    void load();
    const onFocus = () => void load();
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [load]);

  return (
    <section className="mx-auto flex max-w-3xl flex-col gap-4 p-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(m.requestsTitle)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(m.requestsIntro)}</p>
        </div>
        <Button onClick={() => void load()}>{fm(m.refresh)}</Button>
      </div>
      {failed ? (
        <div role="alert" className="flex items-center gap-3 text-sm text-fg">
          {fm(m.requestsFailed)}
          <Button size="sm" onClick={() => void load()}>
            {fm(m.retry)}
          </Button>
        </div>
      ) : items === null ? (
        <p className="text-sm text-fg-muted">{fm(m.requestsLoading)}</p>
      ) : items.length === 0 ? (
        <p className="text-sm text-fg">{fm(m.requestsEmpty)}</p>
      ) : (
        <ul className="flex flex-col gap-3">
          {items.map((item) => (
            <li key={item.id} className="rounded border border-border p-4">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <h2 className="text-base font-semibold text-fg">{item.title}</h2>
                <span className="text-xs text-fg-muted">
                  {fm(m.meta, {
                    number: item.number,
                    date: formatDate(item.reported_at.slice(0, 10), { locale }),
                  })}
                </span>
              </div>
              <div className="mt-2">
                <StatusTimeline request={item} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
