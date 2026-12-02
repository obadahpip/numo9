"use client";

/**
 * Max-buildable indicator (H-08-T08, T09; wireframe H-08.3 markers 1–2): "Can build up to N at
 * <location>" with the limiting component named. Green when the stock is enough for the wanted
 * quantity, amber when fewer can be built, red when none, grey without an active bill. The
 * explanation (on hand ÷ gross quantity per unit, the lowest wins; back-order components flagged,
 * not limiting) is always in the text, never only in a tooltip.
 */
import type { ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import type { MaxBuildable } from "./assemblyApi";
import { indicatorState, type IndicatorState } from "./assemblyMath";
import { am } from "./assemblyMessages";

const TONES: Record<IndicatorState, string> = {
  enough: "border-border-success bg-surface-success-subtle",
  fewer: "border-border bg-surface-warning-subtle",
  none: "border-border-danger bg-surface-danger-subtle",
  unlimited: "border-border-success bg-surface-success-subtle",
  noBill: "border-border bg-surface-muted",
};

export function MaxBuildableIndicator({
  max,
  wanted = "1",
  children,
}: Readonly<{
  /** The API's answer for the version in force, or null when the item has no active bill. */
  max: MaxBuildable | null;
  /** The quantity the user wants (green when it can be built). */
  wanted?: string;
  /** Actions (Build…). */
  children?: ReactNode;
}>) {
  const fm = useFormatMessage();
  const state = indicatorState(max, wanted);
  const where = max?.location?.name ?? "";
  const limiting = max?.limiting
    ? max.components.find((row) => row.component.id === max.limiting?.id)
    : undefined;
  const label = (row: { component: { code: string; name: string } }) =>
    `${row.component.code} ${row.component.name}`;
  const backorders = (max?.components ?? []).filter((row) => row.backorder_allowed);

  let title: string;
  let detail = "";
  if (state === "noBill") {
    title = fm(am.noActiveBill);
    detail = fm(am.noActiveBillHint);
  } else if (state === "unlimited") {
    title = fm(am.noLimit, { location: where });
    detail = fm(am.noLimitHint);
  } else if (state === "none") {
    title = fm(am.cantBuild);
    detail = limiting
      ? fm(am.noneOf, { component: label(limiting), location: where, onHand: limiting.on_hand })
      : "";
  } else {
    title = fm(am.canBuild, { count: max?.quantity ?? "0", location: where });
    detail = limiting
      ? fm(am.limitedBy, { component: label(limiting), onHand: limiting.on_hand })
      : "";
  }

  return (
    <section
      aria-label={fm(am.maxTitle)}
      className={`flex flex-wrap items-center justify-between gap-3 rounded-lg border p-3 ${TONES[state]}`}
      data-max-buildable={state}
    >
      <div className="flex flex-col gap-1">
        <p className="text-base font-semibold text-fg" data-max-title="">
          {title}
        </p>
        {detail ? (
          <p className="text-sm text-fg" data-max-limiting={max?.limiting?.id ?? ""}>
            {detail}
          </p>
        ) : null}
        {state !== "noBill" ? <p className="text-xs text-fg-muted">{fm(am.maxHow)}</p> : null}
        {backorders.length ? (
          <p className="text-xs text-fg-muted" data-max-backorder="">
            {fm(am.backorderFlag, { components: backorders.map(label).join(", ") })}
          </p>
        ) : null}
      </div>
      {children ? <div className="flex gap-2">{children}</div> : null}
    </section>
  );
}
