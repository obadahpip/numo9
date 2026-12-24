"use client";

/**
 * The returns of one kind of registration, one screen for both: GST/HST (G-03-T11),
 * `/o/:org/tax/returns`, and QST (G-04-T08), `/o/:org/tax/returns/qst` — a registration's filing
 * periods (each with its own frequency), each with its return (status, version) or "Prepare
 * return"; preparing opens the shared worksheet. A filed period shows the lock (G-03-T12). The
 * GST/HST screen links to the QST returns only for a Quebec registrant (hidden, not gated).
 */
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  LockIcon,
  SkeletonText,
  formatDate,
  type AppLocale,
} from "@numo9/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import type { Registration } from "@/settings/general/registrations";
import { useFormatMessage } from "@/i18n";
import { filingApi, type FilingPeriod } from "@/tax/filing/api";

import {
  combinedUrl,
  returnUrl,
  returnsListUrl,
  returnsApi,
  type ReturnKind,
  type TaxReturn,
} from "./api";
import { retm } from "./messages";
import { returnRegistrations } from "./registrations";

export interface ReturnsScreenProps {
  org: string;
  /** GST/HST (default) or QST returns. */
  kind?: ReturnKind;
}

export function ReturnsScreen({ org, kind = "rt" }: ReturnsScreenProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const router = useRouter();
  const [registrations, setRegistrations] = useState<Registration[] | null>(null);
  const [chosen, setChosen] = useState("");
  const [periods, setPeriods] = useState<FilingPeriod[] | null>(null);
  const [showUpcoming, setShowUpcoming] = useState(false);
  const [returns, setReturns] = useState<TaxReturn[]>([]);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [hasOther, setHasOther] = useState(false);
  const other: ReturnKind = kind === "qst" ? "rt" : "qst";

  const loadRegistrations = useCallback(async () => {
    setFailed(false);
    const answer = await returnRegistrations(org);
    if (answer.status !== 200 || !answer.body) return setFailed(true);
    const filing = answer.body.filter((r) => r.type === kind);
    setHasOther(answer.body.some((r) => r.type === other));
    setRegistrations(filing);
    setChosen((current) => current || filing[0]?.id || "");
  }, [org, kind, other]);

  useEffect(() => {
    void loadRegistrations();
  }, [loadRegistrations]);

  const loadPeriods = useCallback(async () => {
    if (!chosen) return;
    setPeriods(null);
    const [found, made] = await Promise.all([
      filingApi.periods(org, chosen),
      returnsApi.list(org, chosen),
    ]);
    if (found.status !== 200 || made.status !== 200) return setFailed(true);
    setPeriods([...found.body.results].reverse());
    setReturns(made.body.returns);
  }, [org, chosen]);

  useEffect(() => {
    void loadPeriods();
  }, [loadPeriods]);

  // Periods up to the current one, the ones needing attention first (overdue, then the most
  // recent); periods that have not started yet stay behind "Show upcoming".
  const today = new Date().toISOString().slice(0, 10);
  const soon = new Date(Date.now() + 30 * 86_400_000).toISOString().slice(0, 10);
  const needsFiling = (period: FilingPeriod) =>
    period.status !== "filed" && period.status !== "paid" && period.due_date < today;
  const started = (periods ?? []).filter((period) => period.start <= today);
  const upcoming = (periods ?? [])
    .filter((period) => period.start > today)
    .sort((a, b) => a.start.localeCompare(b.start));
  const upcomingCount = upcoming.length;
  const shownPeriods = [
    ...started.filter(needsFiling).sort((a, b) => a.due_date.localeCompare(b.due_date)),
    ...started.filter((period) => !needsFiling(period)).sort((a, b) => b.end.localeCompare(a.end)),
    ...(showUpcoming ? upcoming : []),
  ];

  async function prepare(period: string) {
    setBusy(period);
    setError("");
    const answer =
      kind === "qst"
        ? await returnsApi.qstGenerate(org, period)
        : await returnsApi.generate(org, period);
    setBusy("");
    if (answer.status === 201) router.push(returnUrl(org, answer.body.id));
    else setError(answer.body?.detail ?? fm(retm.loadFailed));
  }

  if (failed) {
    return (
      <ErrorState
        title={fm(retm.loadFailed)}
        retryLabel={fm(retm.retry)}
        onRetry={() => void loadRegistrations()}
      />
    );
  }

  const latest = (period: string) =>
    returns.filter((r) => r.period.id === period).sort((a, b) => b.version - a.version)[0];

  return (
    <div className="flex flex-col gap-4" data-testid="returns-screen" data-kind={kind}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">
            {fm(kind === "qst" ? retm.listTitleQst : retm.listTitle)}
          </h1>
          <p className="max-w-3xl text-sm text-fg-muted">
            {fm(kind === "qst" ? retm.listIntroQst : retm.listIntro)}
          </p>
        </div>
        {hasOther ? (
          <div className="flex flex-col items-end gap-1 text-sm">
            <Link href={returnsListUrl(org, other)} data-testid="returns-other-kind">
              {fm(other === "qst" ? retm.qstLink : retm.gstLink)}
            </Link>
            <Link href={combinedUrl(org)} data-testid="returns-combined">
              {fm(retm.combinedLink)}
            </Link>
          </div>
        ) : null}
      </div>
      {registrations === null ? (
        <SkeletonText lines={4} />
      ) : registrations.length === 0 ? (
        <EmptyState
          title={fm(kind === "qst" ? retm.noRegistrationQst : retm.noRegistration)}
          compact
        />
      ) : (
        <>
          {registrations.length > 1 ? (
            <label className="flex max-w-sm flex-col text-sm">
              {fm(retm.registration)}
              <select
                className="rounded-md border border-border-strong px-2 py-2"
                value={chosen}
                onChange={(e) => setChosen(e.target.value)}
              >
                {registrations.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.display_number || r.number}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
          {error ? (
            <p role="alert" className="text-sm text-fg-danger">
              {error}
            </p>
          ) : null}
          {periods === null ? (
            <SkeletonText lines={4} />
          ) : periods.length === 0 ? (
            <EmptyState title={fm(retm.noPeriods)} compact />
          ) : (
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full max-w-4xl text-sm" data-testid="returns-periods">
                <thead>
                  <tr className="text-fg-muted">
                    <th className="py-1 text-start font-medium">{fm(retm.period)}</th>
                    <th className="py-1 text-start font-medium">{fm(retm.due)}</th>
                    <th className="py-1 text-start font-medium">{fm(retm.statusHeading)}</th>
                    <th className="py-1 text-end font-medium">
                      <span className="sr-only">{fm(retm.actionsHeading)}</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {shownPeriods.map((period) => {
                    const made = latest(period.id);
                    const locked = period.status === "filed" || period.status === "paid";
                    const ended = period.end < today;
                    const overdue = !locked && period.due_date < today;
                    const dueSoon = !locked && !overdue && ended && period.due_date <= soon;
                    return (
                      <tr
                        key={period.id}
                        className="border-t border-border"
                        data-period={period.start}
                      >
                        <td className="py-2">
                          <span className="inline-flex items-center gap-1">
                            {locked ? (
                              <span
                                role="img"
                                aria-label={fm(retm.locked)}
                                data-testid="period-lock"
                                className="inline-flex"
                              >
                                <LockIcon />
                              </span>
                            ) : null}
                            {fm(retm.range, {
                              start: formatDate(period.start, { locale }),
                              end: formatDate(period.end, { locale }),
                            })}
                          </span>
                        </td>
                        <td className="py-2">
                          <span className="inline-flex flex-wrap items-center gap-2">
                            {formatDate(period.due_date, { locale })}
                            {overdue ? (
                              <Badge tone="danger">{fm(retm.overdue)}</Badge>
                            ) : dueSoon ? (
                              <Badge tone="warning">{fm(retm.dueSoon)}</Badge>
                            ) : null}
                          </span>
                        </td>
                        <td className="py-2">
                          {made && made.version > 1
                            ? fm(retm.statusVersion, { status: made.status, version: made.version })
                            : fm(retm.status, { status: made?.status ?? "none" })}
                        </td>
                        <td className="py-2 text-end">
                          {made ? (
                            <Link href={returnUrl(org, made.id)}>{fm(retm.open)}</Link>
                          ) : (
                            <Button
                              size="sm"
                              loading={busy === period.id}
                              // A return is prepared once its period has ended.
                              disabled={busy !== "" || !ended}
                              title={ended ? undefined : fm(retm.notEnded)}
                              onClick={() => void prepare(period.id)}
                            >
                              {fm(retm.prepare)}
                            </Button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {upcomingCount > 0 ? (
                <Button
                  size="sm"
                  variant="secondary"
                  className="mt-3"
                  aria-expanded={showUpcoming}
                  onClick={() => setShowUpcoming((value) => !value)}
                  data-upcoming-toggle=""
                >
                  {fm(showUpcoming ? retm.hideUpcoming : retm.showUpcoming, {
                    count: upcomingCount,
                  })}
                </Button>
              ) : null}
            </div>
          )}
        </>
      )}
    </div>
  );
}
