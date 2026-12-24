"use client";

/**
 * Console → Operations › Monitoring (S-04-T12): production health read through the internal
 * API (`GET /api/v1/platform/ops/monitoring`) — the SLO status tiles from Prometheus with a
 * traffic-light state (word + colour, never colour alone), the open alerts (each names metric,
 * threshold, duration and its runbook link), the endpoints answering 5xx in the last hour, the
 * API p95 over 24 hours and the incident list fed by Alertmanager. Prometheus unreachable → the
 * tiles say "Unknown" and a notice explains it; the alerts and incidents still show.
 */
import { ErrorState, formatDateTime, formatNumber, formatTime, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { TrendChart } from "../metrics/TrendChart";
import { getMonitoring, type Incident, type Monitoring, type StatusTile } from "./api";
import { m } from "./messages";

const STATE_CLASS: Record<StatusTile["state"], string> = {
  ok: "border-green-700 bg-green-50",
  breach: "border-red-700 bg-red-50",
  unknown: "border-border bg-bg-subtle",
};
const STATE_LABEL = { ok: m.stateOk, breach: m.stateBreach, unknown: m.stateUnknown } as const;
const SEVERITY_LABEL: Record<string, (typeof m)[keyof typeof m]> = {
  critical: m.severity_critical,
  warning: m.severity_warning,
  info: m.severity_info,
};

export function MonitoringScreen() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<Monitoring | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void getMonitoring().then((result) => {
      if (cancelled) return;
      if (result.status === 200) {
        setData(result.body);
        setFailed(false);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  if (failed) {
    return (
      <ErrorState
        title={fm(m.loadFailed)}
        retryLabel={fm(m.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }
  if (data === null) return <p className="text-sm text-fg-muted">{fm(m.loading)}</p>;

  const when = (iso: string) => formatDateTime(iso, { locale });
  const percent = (value: number) =>
    `${formatNumber(Number((value * 100).toFixed(2)), { locale, maximumFractionDigits: 2 })} %`;
  const amount = (tile: Pick<StatusTile, "unit">, value: number) =>
    tile.unit === "ratio"
      ? percent(value)
      : fm(m.seconds, { value: formatNumber(Number(value.toFixed(2)), { locale }) });

  return (
    <div className="flex flex-col gap-6" data-console-monitoring="">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(m.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">
          {fm(m.intro, { time: when(data.generated_at) })}
        </p>
      </div>

      {!data.prometheus.reachable && (
        <p
          role="status"
          className="rounded border border-border-strong p-3 text-sm"
          data-prometheus-down=""
        >
          {fm(data.prometheus.configured ? m.prometheusDown : m.prometheusOff)}
        </p>
      )}

      {/* With no metrics server every tile reads "Unknown": the note above says why instead. */}
      <section
        aria-labelledby="ops-status"
        className="flex flex-col gap-3"
        hidden={!data.prometheus.configured}
      >
        <h2 id="ops-status" className="text-lg font-semibold text-fg">
          {fm(m.statusHeading)}
        </h2>
        <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {data.tiles.map((tile) => (
            <li
              key={tile.key}
              data-tile={tile.key}
              data-state={tile.state}
              className={`flex flex-col gap-1 rounded-lg border-2 p-4 ${STATE_CLASS[tile.state]}`}
            >
              <span className="text-xs font-semibold text-fg-muted">{fm(m[tile.key])}</span>
              <span className="text-2xl font-semibold tracking-tight text-fg" data-tile-value="">
                {tile.value === null ? fm(m.none) : amount(tile, tile.value)}
              </span>
              <span className="text-sm font-semibold text-fg" data-tile-state="">
                {fm(STATE_LABEL[tile.state])}
              </span>
              <span className="text-xs text-fg-muted">
                {fm(tile.better === "higher" ? m.targetHigher : m.targetLower, {
                  target: amount(tile, tile.target),
                })}
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="ops-alerts" className="flex flex-col gap-3">
        <h2 id="ops-alerts" className="text-lg font-semibold text-fg">
          {fm(m.alertsHeading)}
        </h2>
        {data.alerts.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(m.noAlerts)}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {data.alerts.map((alert) => (
              <AlertItem key={alert.id} alert={alert} when={when} />
            ))}
          </ul>
        )}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section aria-labelledby="ops-errors" className="flex flex-col gap-3">
          <h2 id="ops-errors" className="text-lg font-semibold text-fg">
            {fm(m.errorsHeading)}
          </h2>
          {data.top_errors.length === 0 ? (
            <p className="text-sm text-fg-muted">{fm(m.noErrors)}</p>
          ) : (
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm">
                <thead>
                  <tr>
                    <th scope="col" className="text-start">
                      {fm(m.view)}
                    </th>
                    <th scope="col" className="text-end">
                      {fm(m.errors)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.top_errors.map((row) => (
                    <tr key={row.view}>
                      <td className="font-mono">{row.view}</td>
                      <td className="text-end">
                        {formatNumber(Math.round(row.count), { locale })}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section aria-labelledby="ops-latency" className="flex flex-col gap-3">
          <h2 id="ops-latency" className="text-lg font-semibold text-fg">
            {fm(m.latencyHeading)}
          </h2>
          {data.latency.length === 0 ? (
            <p className="text-sm text-fg-muted">{fm(m.noLatency)}</p>
          ) : (
            <TrendChart
              label={fm(m.latencyChart)}
              points={data.latency.map((point) => ({ date: point.t, value: point.value }))}
              format={(value) => amount({ unit: "seconds" }, value)}
              formatDate={(iso) => formatTime(iso, { locale })}
            />
          )}
        </section>
      </div>

      <section aria-labelledby="ops-incidents" className="flex flex-col gap-3">
        <h2 id="ops-incidents" className="text-lg font-semibold text-fg">
          {fm(m.incidentsHeading)}
        </h2>
        {data.incidents.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(m.noIncidents)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-incidents="">
              <thead>
                <tr>
                  <th scope="col" className="text-start">
                    {fm(m.alert)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.status)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.started)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.ended)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.incidents.map((incident) => (
                  <tr key={incident.id}>
                    <td>
                      <span className="font-semibold">{incident.alertname}</span>
                      <span className="block text-xs text-fg-muted">{incident.summary}</span>
                    </td>
                    <td>{fm(incident.status === "firing" ? m.firing : m.resolved)}</td>
                    <td>{when(incident.started_at)}</td>
                    <td>{incident.ended_at ? when(incident.ended_at) : fm(m.none)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function AlertItem({ alert, when }: { alert: Incident; when: (iso: string) => string }) {
  const fm = useFormatMessage();
  const severity = SEVERITY_LABEL[alert.severity];
  return (
    <li
      className={`flex flex-col gap-1 rounded border-s-4 p-3 ${
        alert.severity === "critical" ? "border-red-700" : "border-amber-600"
      } bg-bg-subtle`}
      data-alert={alert.alertname}
    >
      <span className="text-sm font-semibold text-fg">
        {severity
          ? fm(m.alertTitle, {
              severity: fm(severity),
              summary: alert.summary || alert.alertname,
            })
          : alert.summary || alert.alertname}
      </span>
      <span className="text-sm text-fg">
        {fm(m.alertLine, {
          metric: alert.metric,
          threshold: alert.threshold,
          duration: alert.duration,
        })}
      </span>
      <span className="text-xs text-fg-muted">
        {fm(m.since, { time: when(alert.started_at) })}
        {alert.runbook_url && (
          <>
            {" · "}
            <a
              href={alert.runbook_url}
              className="text-fg-link underline"
              target="_blank"
              rel="noreferrer"
            >
              {fm(m.runbook, { id: alert.runbook })}
            </a>
          </>
        )}
      </span>
    </li>
  );
}
