"use client";

/**
 * Installation activity (W-02-T22): the app's API calls (method, path, status, time — never a
 * body) and webhook deliveries, newest first, with the health indicator — green when calls
 * succeed, red with the fix when the last attempts failed (the owner is notified too).
 */
import { Badge, ErrorState, SkeletonText, type BadgeTone } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { getActivity, isError, type Activity, type ActivityDelivery, type Health } from "./api";
import { a } from "./activityMessages";
import { m } from "./messages";

const HEALTH: Record<Health["state"], [keyof typeof a, BadgeTone]> = {
  healthy: ["healthy", "success"],
  failing: ["failing", "danger"],
  idle: ["idle", "neutral"],
  suspended: ["suspended", "warning"],
};

const DELIVERY: Record<ActivityDelivery["status"], keyof typeof a> = {
  succeeded: "delivered",
  failed: "deliveryFailed",
  pending: "scheduled",
  abandoned: "abandoned",
};

export function ActivityPanel({
  org,
  installation,
}: Readonly<{ org: string; installation: string }>) {
  const fm = useFormatMessage();
  const locale = String(useLocale());
  const [data, setData] = useState<Activity | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void getActivity(org, installation).then((result) => {
      if (cancelled) return;
      if (result.status === 200 && !isError(result.body)) {
        setData(result.body);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [org, installation, attempt]);

  const when = (value: string | null) =>
    value
      ? new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(
          new Date(value),
        )
      : "—";

  return (
    <section
      aria-labelledby="app-activity"
      className="flex flex-col gap-4"
      id="activity"
      data-activity=""
    >
      <h2 id="app-activity" className="text-lg font-semibold text-fg">
        {fm(a.title)}
      </h2>
      {failed ? (
        <ErrorState
          title={fm(a.loadFailed)}
          retryLabel={fm(m.retry)}
          onRetry={() => setAttempt((n) => n + 1)}
          headingLevel={3}
        />
      ) : !data ? (
        <SkeletonText lines={4} />
      ) : (
        <>
          <HealthLine health={data.health} lastCall={when(data.health.last_call_at)} />
          <h3 className="font-semibold text-fg">{fm(a.calls)}</h3>
          {data.calls.length === 0 ? (
            <p className="text-sm text-fg-muted">{fm(a.noCalls)}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-start text-sm" data-calls="">
                <thead>
                  <tr className="text-fg-muted">
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(a.when)}
                    </th>
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(a.request)}
                    </th>
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(a.status)}
                    </th>
                    <th scope="col" className="py-1 text-end font-medium">
                      {fm(a.time)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.calls.map((row, index) => (
                    <tr key={`${row.at}-${index}`} className="border-t border-border">
                      <td className="py-1">{when(row.at)}</td>
                      <td className="py-1 font-mono text-xs">
                        <span className="me-2">{row.method}</span>
                        <span>{row.path}</span>
                      </td>
                      <td className={row.status_code >= 400 ? "py-1 text-fg-danger" : "py-1"}>
                        {row.status_code}
                      </td>
                      <td className="py-1 text-end tabular-nums">{row.latency_ms}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <h3 className="font-semibold text-fg">{fm(a.deliveries)}</h3>
          {data.deliveries.length === 0 ? (
            <p className="text-sm text-fg-muted">{fm(a.noDeliveries)}</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm" data-deliveries="">
                <thead>
                  <tr className="text-fg-muted">
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(a.when)}
                    </th>
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(a.event)}
                    </th>
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(a.attempt)}
                    </th>
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(a.result)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.deliveries.map((row, index) => (
                    <tr key={`${row.at}-${index}`} className="border-t border-border">
                      <td className="py-1">{when(row.at)}</td>
                      <td className="py-1 font-mono text-xs">{row.event_type}</td>
                      <td className="py-1 tabular-nums">{row.attempt}</td>
                      <td className={row.status === "failed" ? "py-1 text-fg-danger" : "py-1"}>
                        <span className="me-1">{fm(a[DELIVERY[row.status]])}</span>
                        {row.status_code ? <span>{row.status_code}</span> : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function HealthLine({ health, lastCall }: Readonly<{ health: Health; lastCall: string }>) {
  const fm = useFormatMessage();
  const [label, tone] = HEALTH[health.state];
  return (
    <div
      className={
        health.state === "failing"
          ? "flex flex-col gap-1 rounded-lg border border-border-danger bg-surface-danger-subtle p-4"
          : "flex flex-col gap-1"
      }
      role={health.state === "failing" ? "alert" : undefined}
      data-health={health.state}
    >
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="font-medium text-fg">{fm(a.health)}</span>
        <Badge tone={tone} dot>
          {fm(a[label])}
        </Badge>
        {health.last_call_at ? (
          <span className="text-fg-muted">{fm(a.lastCall, { date: lastCall })}</span>
        ) : null}
      </div>
      {health.message ? <p className="text-sm text-fg">{health.message}</p> : null}
    </div>
  );
}
