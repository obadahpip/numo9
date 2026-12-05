/**
 * The dashboard widget "Management KPIs" (H-13-T10, K-05 widget `management_kpis`, wireframe
 * H-13.4 markers 4–6): up to four KPIs of a group for the month or year to date — name, value with
 * its unit (n/a with the reason), the threshold status in words (Badge tone only repeats it) — and
 * the link to the KPI dashboard with the same period. Gating is the dashboard's (402 gate panel).
 */
import { Badge, type AppLocale } from "@numo9/ui";
import Link from "next/link";

import type { useFormatMessage } from "@/i18n";

import { formatKpiValue } from "./KpiDashboard";
import type { KpiRow } from "./kpiApi";
import { kwm } from "./widgetMessages";

type Fm = ReturnType<typeof useFormatMessage>;

export interface ManagementKpisData {
  kpis?: Pick<
    KpiRow,
    "key" | "name" | "unit" | "decimals" | "value" | "status" | "message" | "default_formula"
  >[];
  href?: string;
}

const TONES = { on_target: "success", watch: "warning", alert: "danger" } as const;

export function ManagementKpisBody({
  data,
  locale,
  fm,
}: Readonly<{ data: ManagementKpisData; locale: AppLocale; fm: Fm }>) {
  const kpis = data.kpis ?? [];
  return (
    <div className="flex flex-col gap-3 text-sm">
      {kpis.length === 0 ? (
        <p className="text-fg-muted" data-widget-empty="">
          {fm(kwm.empty)}
        </p>
      ) : (
        <ul aria-label={fm(kwm.list)} className="flex flex-col divide-y divide-border">
          {kpis.map((kpi) => (
            <li key={kpi.key} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <span className="flex flex-col">
                <span>{kpi.name}</span>
                {kpi.value === null ? (
                  <span className="text-xs text-fg-muted">{kpi.message}</span>
                ) : null}
              </span>
              <span className="flex items-center gap-2">
                <span className="font-semibold tabular-nums" data-widget-kpi-value="">
                  {formatKpiValue(kpi, kpi.value, locale, fm)}
                </span>
                {kpi.status ? (
                  <Badge tone={TONES[kpi.status]}>{fm(kwm.status, { status: kpi.status })}</Badge>
                ) : null}
              </span>
            </li>
          ))}
        </ul>
      )}
      {data.href ? (
        <Link href={data.href} className="text-fg-accent underline">
          {fm(kwm.open)}
        </Link>
      ) : null}
    </div>
  );
}
