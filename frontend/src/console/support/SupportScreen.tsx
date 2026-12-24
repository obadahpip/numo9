"use client";

/**
 * Console → Support (T-05H-T09): the SLA dashboard (KPI tiles over 30 days: open tickets,
 * breached, at risk, acknowledged on time, median time to acknowledge, resolved on time; open by
 * severity) and the queue — the mirror of the GitHub "Hypercare" board with each ticket's SLA
 * clock. A breached ticket's row is red, an at-risk one amber; the state is also written (never
 * colour alone). Filters: severity, SLA state, open only, search. Keys: J / K move the selection,
 * A acknowledges the selected ticket.
 */
import {
  Button,
  ErrorState,
  formatDateTime,
  formatMoney,
  formatNumber,
  INPUT_BASE,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { usePlatformMe } from "@/console/shell/ConsoleFrame";
import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  acknowledge,
  getDashboard,
  getIntegrity,
  getQueue,
  screenshotUrl,
  type Dashboard,
  type Integrity,
  type QueueFilters,
  type QueueRow,
  type SlaState,
} from "./api";
import { m } from "./messages";

const ET = "America/Toronto";
const ROW_CLASS: Record<SlaState, string> = {
  breached: "bg-surface-danger-subtle",
  at_risk: "bg-surface-warning-subtle",
  on_track: "",
  met: "",
};
const STATE_TEXT: Record<SlaState, string> = {
  breached: "font-semibold text-fg-danger",
  at_risk: "font-semibold text-fg-warning",
  on_track: "text-fg",
  met: "text-fg-muted",
};
const STATE_LABEL: Record<SlaState, MessageDescriptor> = {
  on_track: m.state_on_track,
  at_risk: m.state_at_risk,
  breached: m.state_breached,
  met: m.state_met,
};
const STATUS_LABEL: Record<string, MessageDescriptor> = {
  received: m.status_received,
  acknowledged: m.status_acknowledged,
  in_progress: m.status_in_progress,
  fix_released: m.status_fix_released,
  closed: m.status_closed,
};
const SEVERITIES = ["sev-1", "sev-2", "sev-3", "sev-4"] as const;
const STATES: SlaState[] = ["breached", "at_risk", "on_track", "met"];

function Tile({ label, value, detail }: { label: string; value: string; detail?: string }) {
  return (
    <div className="rounded border border-border p-3">
      <dt className="text-xs text-fg-muted">{label}</dt>
      <dd className="text-xl font-semibold text-fg">{value}</dd>
      {detail ? <dd className="text-xs text-fg-muted">{detail}</dd> : null}
    </div>
  );
}

const CHECK_LABEL: Record<string, MessageDescriptor> = {
  trial_balance: m.check_trial_balance,
  ar_ap_subledger: m.check_ar_ap_subledger,
  ar_open_revisions: m.check_ar_open_revisions,
  inventory_valuation: m.check_inventory_valuation,
  loan_schedule: m.check_loan_schedule,
  stripe_clearing: m.check_stripe_clearing,
  tax_payment_status: m.check_tax_payment_status,
};

function IntegritySection({
  data,
  when,
}: {
  data: Integrity;
  when: (iso: string | null) => string;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const id = useId();
  const label = (check: string) => {
    const found = CHECK_LABEL[check];
    return found ? fm(found) : check;
  };
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2" data-testid="integrity">
      <h2 id={id} className="text-lg font-semibold text-fg">
        {fm(m.integrityHeading)}
      </h2>
      {data.run === null ? (
        <p className="text-sm text-fg-muted">{fm(m.integrityNever)}</p>
      ) : data.failures === 0 ? (
        <p className="text-sm text-fg">
          {fm(m.integrityOk, { count: data.organisations, time: when(data.started_at) })}
        </p>
      ) : (
        <>
          <p role="alert" className="text-sm font-semibold text-fg-danger">
            {fm(m.integrityFailing, { count: data.failures, time: when(data.started_at) })}
          </p>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm">
              <thead>
                <tr>
                  <th scope="col" className="text-start">
                    {fm(m.colOrg)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.integrityCheck)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.integrityResult)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(m.integrityDifference)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.failing.map((row) => (
                  <tr
                    key={`${row.org}-${row.check}`}
                    className="border-t border-border bg-surface-danger-subtle"
                  >
                    <td className="py-1 pe-2">{row.org_name}</td>
                    <td className="py-1 pe-2">{label(row.check)}</td>
                    <td className="py-1 pe-2 font-semibold text-fg-danger">
                      {fm(row.status === "error" ? m.integrity_error : m.integrity_failed)}
                    </td>
                    <td className="py-1 text-end tabular-nums">
                      {formatMoney(String(row.difference), { locale })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}

export function SupportScreen() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const me = usePlatformMe();
  const canManage = me?.permissions.includes("platform.support.manage") ?? false;
  const ids = useId();
  const [filters, setFilters] = useState<QueueFilters>({ open: true });
  const [rows, setRows] = useState<QueueRow[] | null>(null);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [integrity, setIntegrity] = useState<Integrity | null>(null);
  const [loadedAt, setLoadedAt] = useState<string>("");
  const [failed, setFailed] = useState(false);
  const [selected, setSelected] = useState(0);
  const [notice, setNotice] = useState("");
  const table = useRef<HTMLTableElement>(null);

  const load = useCallback(async () => {
    const [queue, kpis, checks] = await Promise.all([
      getQueue(filters),
      getDashboard(30),
      getIntegrity(),
    ]);
    if (checks.status === 200) setIntegrity(checks.body);
    if (queue.status === 200 && kpis.status === 200) {
      setRows(queue.body.requests);
      setDashboard(kpis.body);
      setLoadedAt(kpis.body.generated_at);
      setFailed(false);
    } else setFailed(true);
  }, [filters]);

  useEffect(() => {
    void load();
  }, [load]);

  const doAcknowledge = useCallback(
    async (row: QueueRow) => {
      const result = await acknowledge(row.id);
      if (result.status === 200) {
        setNotice(fm(m.acknowledged, { number: row.number }));
        await load();
      }
    },
    [fm, load],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName)) return;
      if (event.ctrlKey || event.metaKey || event.altKey || !rows?.length) return;
      const key = event.key.toLowerCase();
      if (key === "j") setSelected((index) => Math.min(rows.length - 1, index + 1));
      else if (key === "k") setSelected((index) => Math.max(0, index - 1));
      else if (key === "a" && canManage) {
        const row = rows[selected];
        if (row && !row.acknowledged_at) void doAcknowledge(row);
      } else return;
      event.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [rows, selected, canManage, doAcknowledge]);

  useEffect(() => {
    table.current?.querySelector<HTMLElement>(`[data-row="${selected}"]`)?.scrollIntoView?.({
      block: "nearest",
    });
  }, [selected]);

  if (failed) {
    return (
      <ErrorState
        title={fm(m.loadFailed)}
        retryLabel={fm(m.retry)}
        onRetry={() => void load()}
        headingLevel={2}
      />
    );
  }
  if (rows === null || dashboard === null) {
    return <p className="text-sm text-fg-muted">{fm(m.loading)}</p>;
  }

  const when = (iso: string | null) =>
    iso ? formatDateTime(iso, { locale, timeZone: ET }) : fm(m.none);
  const statusText = (status: string) => {
    const label = STATUS_LABEL[status];
    return label ? fm(label) : status;
  };
  const share = (value: number | null) =>
    value === null ? fm(m.noData) : `${formatNumber(Math.round(value * 1000) / 10, { locale })} %`;
  const hours = (value: number | null) =>
    value === null ? fm(m.noData) : fm(m.hours, { hours: value });

  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(m.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(m.intro, { time: when(loadedAt) })}</p>
      </div>
      <p role="status" className="sr-only">
        {notice}
      </p>

      <section aria-labelledby={`${ids}-kpi`} className="flex flex-col gap-3">
        <h2 id={`${ids}-kpi`} className="text-lg font-semibold text-fg">
          {fm(m.dashboardHeading)}
        </h2>
        <dl className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6" data-testid="kpis">
          <Tile label={fm(m.kpiOpen)} value={String(dashboard.open)} />
          <Tile label={fm(m.kpiBreached)} value={String(dashboard.breached)} />
          <Tile label={fm(m.kpiAtRisk)} value={String(dashboard.at_risk)} />
          <Tile
            label={fm(m.kpiAckOnTime)}
            value={share(dashboard.acknowledge.compliance)}
            detail={fm(m.kpiOf, {
              done: dashboard.acknowledge.on_time,
              total: dashboard.acknowledge.due,
            })}
          />
          <Tile
            label={fm(m.kpiAckMedian)}
            value={hours(dashboard.acknowledge.median_business_hours)}
          />
          <Tile
            label={fm(m.kpiResolveOnTime)}
            value={share(dashboard.resolve.compliance)}
            detail={fm(m.kpiOf, { done: dashboard.resolve.on_time, total: dashboard.resolve.due })}
          />
        </dl>
        <div>
          <h3 className="text-sm font-semibold text-fg">{fm(m.openBySeverity)}</h3>
          <ul className="flex flex-wrap gap-4 text-sm text-fg">
            {SEVERITIES.map((severity) => (
              <li key={severity}>
                {fm(m.severityCount, {
                  level: severity.slice(4),
                  count: dashboard.open_by_severity[severity] ?? 0,
                })}
              </li>
            ))}
          </ul>
        </div>
      </section>

      {integrity ? <IntegritySection data={integrity} when={when} /> : null}

      <section aria-labelledby={`${ids}-queue`} className="flex flex-col gap-3">
        <h2 id={`${ids}-queue`} className="text-lg font-semibold text-fg">
          {fm(m.queueHeading)}
        </h2>
        <div className="flex flex-wrap items-end gap-4">
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-semibold text-fg">{fm(m.filterSeverity)}</span>
            <select
              className={`${INPUT_BASE} border-border`}
              value={filters.severity ?? ""}
              onChange={(event) => setFilters({ ...filters, severity: event.target.value })}
            >
              <option value="">{fm(m.filterAll)}</option>
              {SEVERITIES.map((severity) => (
                <option key={severity} value={severity}>
                  {fm(m.severity, { level: severity.slice(4) })}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-semibold text-fg">{fm(m.filterState)}</span>
            <select
              className={`${INPUT_BASE} border-border`}
              value={filters.state ?? ""}
              onChange={(event) => setFilters({ ...filters, state: event.target.value })}
            >
              <option value="">{fm(m.filterAll)}</option>
              {STATES.map((state) => (
                <option key={state} value={state}>
                  {fm(STATE_LABEL[state])}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm text-fg">
            <input
              type="checkbox"
              checked={Boolean(filters.open)}
              onChange={(event) => setFilters({ ...filters, open: event.target.checked })}
            />
            {fm(m.filterOpen)}
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-semibold text-fg">{fm(m.search)}</span>
            <input
              type="search"
              className={`${INPUT_BASE} border-border`}
              defaultValue={filters.q ?? ""}
              onKeyDown={(event) => {
                if (event.key === "Enter")
                  setFilters({ ...filters, q: (event.target as HTMLInputElement).value });
              }}
            />
          </label>
        </div>
        <p className="text-xs text-fg-muted">{fm(m.keys)}</p>
        {rows.length === 0 ? (
          <p className="text-sm text-fg">{fm(m.empty)}</p>
        ) : (
          <div className="overflow-x-auto">
            <table ref={table} className="w-full text-sm" data-testid="support-queue">
              <thead>
                <tr className="text-start">
                  <th scope="col" className="text-start">
                    {fm(m.colNumber)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.colTitle)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.colSeverity)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.colOrg)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.colStatus)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.colAckBy)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.colResolveBy)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.colSla)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(m.colAction)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row, index) => (
                  <tr
                    key={row.id}
                    data-row={index}
                    data-sla={row.sla.state}
                    data-selected={index === selected ? "" : undefined}
                    onClick={() => setSelected(index)}
                    className={`border-t border-border ${ROW_CLASS[row.sla.state]} ${
                      index === selected ? "outline outline-2 outline-border-focus" : ""
                    }`}
                  >
                    <td className="py-2 pe-2">{row.number}</td>
                    <td className="py-2 pe-2">
                      <span className="block font-semibold text-fg">{row.title}</span>
                      <span className="block text-xs text-fg-muted">
                        {row.github_number ? (
                          <a
                            href={row.github_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="underline"
                          >
                            {fm(m.onGithub, { number: row.github_number })}
                          </a>
                        ) : (
                          fm(m.notOnGithub)
                        )}
                        {row.has_screenshot ? (
                          <>
                            {" · "}
                            <a href={screenshotUrl(row.id)} className="underline">
                              {fm(m.screenshot)}
                            </a>
                          </>
                        ) : null}
                      </span>
                    </td>
                    <td className="py-2 pe-2">
                      {fm(m.severity, { level: row.severity.slice(4) })}
                    </td>
                    <td className="py-2 pe-2">{row.organisation?.name ?? fm(m.none)}</td>
                    <td className="py-2 pe-2">{statusText(row.status)}</td>
                    <td className="py-2 pe-2">{when(row.sla.acknowledge_by)}</td>
                    <td className="py-2 pe-2">{when(row.sla.resolve_by)}</td>
                    <td className={`py-2 pe-2 ${STATE_TEXT[row.sla.state]}`}>
                      {fm(STATE_LABEL[row.sla.state])}
                      {row.sla.holidays_checked ? null : (
                        <span className="block text-xs font-normal text-fg-muted">
                          {fm(m.holidaysUnchecked)}
                        </span>
                      )}
                    </td>
                    <td className="py-2">
                      {canManage && !row.acknowledged_at ? (
                        <Button size="sm" onClick={() => void doAcknowledge(row)}>
                          {fm(m.acknowledge, { number: row.number })}
                        </Button>
                      ) : null}
                    </td>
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
