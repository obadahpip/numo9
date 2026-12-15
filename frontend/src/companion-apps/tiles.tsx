"use client";

import { Badge, type BadgeTone } from "@numo9/ui";
import { useLocale } from "next-intl";

import { useFormatMessage, type FormatMessage } from "@/i18n";

import type { AppTile } from "./api";
import { m } from "./messages";

/** Monthly add-on price in the active locale's digits (0.00 · 0,00). */
export function usePrice(): (value: string | null) => string {
  const locale = String(useLocale());
  return (value) =>
    new Intl.NumberFormat(locale, { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(
      Number(value ?? 0),
    );
}

export function stateLabel(fm: FormatMessage, tile: AppTile, price: string): [string, BadgeTone] {
  if (tile.state === "installed") {
    return tile.installation?.status === "suspended"
      ? [fm(m.stateSuspended), "warning"]
      : [fm(m.stateInstalled), "success"];
  }
  if (tile.state === "included") return [fm(m.stateIncluded), "info"];
  if (tile.state === "addon") return [fm(m.stateAddon, { price }), "accent"];
  if (tile.state === "coming_soon") return [fm(m.stateComingSoon), "neutral"];
  return [fm(m.stateUnavailable), "warning"];
}

/** The tile's state, never by colour alone (Phase 8 §3.1 rule 4: explicit gating). */
export function StateBadge({ tile }: Readonly<{ tile: AppTile }>) {
  const fm = useFormatMessage();
  const format = usePrice();
  const [label, tone] = stateLabel(fm, tile, format(tile.price_monthly));
  return (
    <Badge tone={tone} dot data-app-state={tile.state}>
      {label}
    </Badge>
  );
}

/** Simple line icons per app (no external artwork, no third-party logos). */
export function AppIcon({ icon }: Readonly<{ icon: string }>) {
  const paths: Record<string, string> = {
    bank: "M3 10h18M5 10v8m4-8v8m6-8v8m4-8v8M3 20h18M12 3l9 5H3l9-5z",
    receipt: "M6 3h12v18l-3-2-3 2-3-2-3 2V3zm3 5h6m-6 4h6m-6 4h4",
    storefront: "M3 9l2-5h14l2 5M4 9v11h16V9M3 9h18M9 20v-6h6v6",
  };
  return (
    <span
      aria-hidden
      className="inline-flex size-10 shrink-0 items-center justify-center rounded-lg bg-surface-accent-subtle text-fg-accent-strong"
    >
      <svg
        viewBox="0 0 24 24"
        className="size-6"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.6}
      >
        <path d={paths[icon] ?? "M4 4h16v16H4z"} strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  );
}
