"use client";

/**
 * The combined GST/HST + QST period view (G-04-T09), `/o/:org/tax/returns/combined`: for a
 * Quebec registrant, the two registrations side by side for a year, each with **its own**
 * filing frequency (a monthly QST next to a quarterly GST/HST) — every period with its due
 * date, status (lock once filed), the current return's net tax and a link to it (or to the
 * list to prepare it).
 */
import { EmptyState, ErrorState, LockIcon, SkeletonText, formatDate, formatMoney } from "@numo9/ui";
import type { AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { returnUrl, returnsApi, returnsListUrl, type CombinedRegistration } from "./api";
import { retm } from "./messages";

export interface CombinedReturnsProps {
  org: string;
  /** The year shown first (default: this year). */
  initialYear?: number;
}

export function CombinedReturns({ org, initialYear }: CombinedReturnsProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [year, setYear] = useState(initialYear ?? new Date().getFullYear());
  const [data, setData] = useState<CombinedRegistration[] | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(async () => {
    setFailed(false);
    setData(null);
    const answer = await returnsApi.combined(org, year);
    if (answer.status === 200 && Array.isArray(answer.body?.registrations))
      setData(answer.body.registrations);
    else setFailed(true);
  }, [org, year]);

  useEffect(() => {
    void load();
  }, [load]);

  if (failed) {
    return (
      <ErrorState
        title={fm(retm.loadFailed)}
        retryLabel={fm(retm.retry)}
        onRetry={() => void load()}
      />
    );
  }
  const money = (value: string) => formatMoney(value, { locale, accounting: true });
  const years = [year - 1, year, year + 1];

  return (
    <div className="flex flex-col gap-4" data-testid="combined-returns">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">{fm(retm.combinedTitle)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(retm.combinedIntro)}</p>
        </div>
        <label className="flex flex-col text-sm">
          {fm(retm.year)}
          <select
            className="rounded-md border border-border-strong px-2 py-2"
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
          >
            {years.map((y) => (
              <option key={y} value={y}>
                {y}
              </option>
            ))}
          </select>
        </label>
      </div>
      {data === null ? (
        <SkeletonText lines={6} />
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {data.map((registration) => (
            <section
              key={registration.id}
              aria-labelledby={`combined-${registration.id}`}
              data-registration={registration.type}
              data-frequency={registration.frequency ?? ""}
            >
              <h2 id={`combined-${registration.id}`} className="font-semibold">
                <Link href={returnsListUrl(org, registration.type)}>
                  {fm(retm.registrationHeading, {
                    kind: registration.type,
                    frequency: registration.frequency ?? "none",
                  })}
                </Link>
              </h2>
              {registration.periods.length === 0 ? (
                <EmptyState title={fm(retm.combinedEmpty)} compact />
              ) : (
                <div className="relative overflow-x-auto" data-table-scroll="">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-fg-muted">
                        <th className="py-1 text-start font-medium">{fm(retm.period)}</th>
                        <th className="py-1 text-start font-medium">{fm(retm.due)}</th>
                        <th className="py-1 text-start font-medium">{fm(retm.statusHeading)}</th>
                        <th className="py-1 text-end font-medium">{fm(retm.netTax)}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {registration.periods.map((period) => {
                        const made = period.return;
                        const range = fm(retm.range, {
                          start: formatDate(period.start, { locale }),
                          end: formatDate(period.end, { locale }),
                        });
                        return (
                          <tr
                            key={period.id}
                            className="border-t border-border"
                            data-period={period.start}
                          >
                            <td className="py-2">
                              <span className="inline-flex items-center gap-1">
                                {period.locked ? (
                                  <span
                                    role="img"
                                    aria-label={fm(retm.locked)}
                                    className="inline-flex"
                                  >
                                    <LockIcon />
                                  </span>
                                ) : null}
                                {made ? <Link href={returnUrl(org, made.id)}>{range}</Link> : range}
                              </span>
                            </td>
                            <td className="py-2">{formatDate(period.due_date, { locale })}</td>
                            <td className="py-2">
                              {fm(retm.status, { status: made?.status ?? "none" })}
                            </td>
                            <td className="py-2 text-end tabular-nums">
                              {made ? money(made.net_tax) : fm(retm.noAmount)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
