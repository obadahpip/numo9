"use client";

/**
 * What is owed, in the page's colour band (Z-03): the total, what is overdue, and the same money
 * by age. Invoices (owed to you) and bills (you owe) open with it. The figures are the overview's
 * (one query source), so the band and the tabs under it agree. A role or a package without them
 * simply has no band figures: the list below doesn't depend on this.
 */
import {
  AgingBar,
  agingTotal,
  formatMoney,
  type AgingBucket,
  type AppLocale,
  type ShellLinkComponent,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

const NextLink: ShellLinkComponent = ({ href, ...props }) => <Link href={href} {...props} />;

export interface OwedByAgeProps {
  /** Reads the buckets; `null` when there is nothing to show (no permission, a failure). */
  load: () => Promise<AgingBucket[] | null>;
  /** Reads them again when this changes (a list reloaded after an action). */
  version?: unknown;
  labels: { owed: string; overdue: string; chart: (total: string) => string; empty: string };
}

export function OwedByAge({ load, version, labels }: Readonly<OwedByAgeProps>) {
  const locale = useLocale() as AppLocale;
  const [buckets, setBuckets] = useState<AgingBucket[] | null | undefined>(undefined);
  const read = useRef(load);
  read.current = load;
  useEffect(() => {
    let live = true;
    read
      .current()
      .then((found) => live && setBuckets(found))
      .catch(() => live && setBuckets(null));
    return () => {
      live = false;
    };
  }, [version]);

  if (buckets === null) return null;
  const owed = agingTotal(buckets ?? []);
  const overdue = agingTotal((buckets ?? []).filter((bucket) => bucket.key !== "current"));
  return (
    <div data-owed-by-age="" aria-busy={buckets === undefined || undefined} className="min-h-32">
      {buckets ? (
        <div className="n9-unmask flex flex-col gap-4">
          <dl className="flex flex-wrap gap-x-10 gap-y-2">
            <div>
              <dt className="text-sm text-fg-muted">{labels.owed}</dt>
              <dd className="figure text-2xl">{formatMoney(owed, { locale })}</dd>
            </div>
            <div>
              <dt className="text-sm text-fg-muted">{labels.overdue}</dt>
              <dd className="figure text-2xl">{formatMoney(overdue, { locale })}</dd>
            </div>
          </dl>
          <AgingBar
            locale={locale}
            linkComponent={NextLink}
            labels={{ chart: labels.chart, empty: labels.empty }}
            buckets={buckets}
          />
        </div>
      ) : null}
    </div>
  );
}
