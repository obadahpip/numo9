"use client";

/**
 * Console → Operations › Backups & restores (S-05-T09): `GET /api/v1/platform/ops/backups` —
 * a traffic-light status (word + colour) with the reasons, last backup, the point-in-time
 * recovery window, the next scheduled run, last verification and last restore drill (with its
 * duration against the 1-hour RTO), the retention tiers and the recent runs reported by the
 * backup jobs.
 */
import { ErrorState, formatDateTime, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useState, type ReactNode } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import { getBackups, type BackupKind, type BackupRun, type Backups } from "./api";
import { b } from "./backupMessages";

const STATUS: Record<Backups["status"], { label: MessageDescriptor; className: string }> = {
  green: { label: b.statusGreen, className: "border-green-700 bg-green-50" },
  amber: { label: b.statusAmber, className: "border-amber-600 bg-amber-50" },
  red: { label: b.statusRed, className: "border-red-700 bg-red-50" },
};
const KIND: Record<BackupKind, MessageDescriptor> = {
  full: b.kind_full,
  diff: b.kind_diff,
  documents: b.kind_documents,
  verify: b.kind_verify,
  archive: b.kind_archive,
  drill: b.kind_drill,
};
const REASON: Record<string, MessageDescriptor> = {
  failed: b.reasonFailed,
  never: b.reasonNever,
  late: b.reasonLate,
  stale: b.reasonStale,
  old: b.reasonOld,
};
const WHAT: Record<string, MessageDescriptor> = {
  database: b.what_database,
  documents: b.what_documents,
  verify: b.what_verify,
  drill: b.what_drill,
};
const TIER: Record<Backups["retention"][number]["tier"], MessageDescriptor> = {
  daily: b.tier_daily,
  weekly_full: b.tier_weekly_full,
  monthly: b.tier_monthly,
  yearly: b.tier_yearly,
};

export function BackupsScreen() {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<Backups | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    void getBackups().then((result) => {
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
        title={fm(b.loadFailed)}
        retryLabel={fm(b.retry)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }
  if (data === null) return <p className="text-sm text-fg-muted">{fm(b.loading)}</p>;

  const when = (iso: string) => formatDateTime(iso, { locale });
  const minutes = (seconds: number) => Math.max(1, Math.round(seconds / 60));
  const runLine = (run: BackupRun | null) =>
    run === null
      ? fm(b.none)
      : fm(b.kindAt, { kind: fm(KIND[run.kind]), time: when(run.finished_at) });
  const outcome = (run: BackupRun | null) =>
    run === null ? null : fm(run.succeeded ? b.succeeded : b.failed);
  const reason = (code: string) => {
    const [what, why] = code.split(".");
    const sentence = REASON[why ?? ""];
    const subject = WHAT[what ?? ""];
    return sentence && subject ? fm(sentence, { what: fm(subject) }) : code;
  };
  const status = STATUS[data.status];
  const next = data.next_runs[0];

  return (
    <div className="flex flex-col gap-6" data-console-backups="">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(b.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">
          {fm(b.intro, { time: when(data.generated_at) })}
        </p>
      </div>

      <section
        aria-label={fm(status.label)}
        data-status={data.status}
        className={`flex flex-col gap-1 rounded-lg border-2 p-4 ${status.className}`}
      >
        <p className="text-lg font-bold text-fg">{fm(status.label)}</p>
        {data.reasons.length > 0 && (
          <ul className="list-disc ps-5 text-sm text-fg">
            {data.reasons.map((code) => (
              <li key={code}>{reason(code)}</li>
            ))}
          </ul>
        )}
      </section>

      <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Tile tile="last-backup" label={fm(b.lastBackup)} value={runLine(data.last_backup)}>
          {outcome(data.last_backup)}
        </Tile>
        <Tile
          tile="pitr"
          label={fm(b.pitr)}
          value={
            data.pitr_window.start
              ? fm(b.pitrRange, { start: when(data.pitr_window.start) })
              : fm(b.none)
          }
        />
        <Tile
          tile="next"
          label={fm(b.nextRun)}
          value={
            next ? fm(b.kindAt, { kind: fm(KIND[next.kind]), time: when(next.at) }) : fm(b.none)
          }
        />
        <Tile tile="verify" label={fm(b.lastVerify)} value={runLine(data.last_verify)}>
          {outcome(data.last_verify)}
        </Tile>
        <Tile tile="drill" label={fm(b.lastDrill)} value={runLine(data.last_drill)}>
          {data.last_drill && (
            <>
              {outcome(data.last_drill)}
              {" · "}
              {fm(b.drillDuration, { minutes: minutes(data.last_drill.duration_seconds) })}
            </>
          )}
        </Tile>
      </ul>

      <section aria-labelledby="ops-retention" className="flex flex-col gap-2">
        <h2 id="ops-retention" className="text-lg font-semibold text-fg">
          {fm(b.retentionHeading)}
        </h2>
        <ul className="list-disc ps-5 text-sm text-fg">
          {data.retention.map((tier) => (
            <li key={tier.tier}>{fm(TIER[tier.tier])}</li>
          ))}
        </ul>
      </section>

      <section aria-labelledby="ops-runs" className="flex flex-col gap-2">
        <h2 id="ops-runs" className="text-lg font-semibold text-fg">
          {fm(b.runsHeading)}
        </h2>
        {data.recent_runs.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(b.noRuns)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm">
              <thead>
                <tr>
                  <th scope="col" className="text-start">
                    {fm(b.colKind)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(b.colOutcome)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(b.colFinished)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(b.colDuration)}
                  </th>
                  <th scope="col" className="text-start">
                    {fm(b.colDetail)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.recent_runs.map((run) => (
                  <tr key={`${run.kind}-${run.finished_at}`}>
                    <td>{fm(KIND[run.kind])}</td>
                    <td>{outcome(run)}</td>
                    <td>{when(run.finished_at)}</td>
                    <td className="text-end">
                      {fm(b.minutes, { minutes: minutes(run.duration_seconds) })}
                    </td>
                    <td className="text-fg-muted">{run.detail}</td>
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

function Tile({
  tile,
  label,
  value,
  children,
}: {
  tile: string;
  label: string;
  value: string;
  children?: ReactNode;
}) {
  return (
    <li data-tile={tile} className="flex flex-col gap-1 rounded-lg border border-border p-4">
      <span className="text-xs font-semibold text-fg-muted">{label}</span>
      <span className="text-sm font-semibold text-fg" data-tile-value="">
        {value}
      </span>
      {children && <span className="text-xs text-fg-muted">{children}</span>}
    </li>
  );
}
