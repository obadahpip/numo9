"use client";

/**
 * Margin health (J-01-T09): green at or above the target margin, amber below it, red below zero —
 * always with the percentage and a word, never by colour alone.
 */
import { Badge, type BadgeTone } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";

import type { MarginHealth, ProjectFigures, ProjectStatus } from "./api";
import { pm } from "./messages";

const TONES: Record<MarginHealth, BadgeTone> = {
  good: "success",
  warning: "warning",
  danger: "danger",
  none: "neutral",
};

export const STATUS_MESSAGES = {
  active: pm.statusActive,
  on_hold: pm.statusOnHold,
  completed: pm.statusCompleted,
  archived: pm.statusArchived,
} satisfies Record<ProjectStatus, unknown>;

export function useHealthLabel() {
  const fm = useFormatMessage();
  return (health: MarginHealth) =>
    fm(
      {
        good: pm.healthGood,
        warning: pm.healthWarning,
        danger: pm.healthDanger,
        none: pm.healthNone,
      }[health],
    );
}

export function HealthChip({
  figures,
}: {
  figures: Pick<ProjectFigures, "margin_pct" | "health">;
}) {
  const fm = useFormatMessage();
  const label = useHealthLabel();
  return (
    <Badge tone={TONES[figures.health]} data-health={figures.health}>
      {figures.margin_pct === null
        ? fm(pm.noMargin)
        : fm(pm.marginHealth, { pct: figures.margin_pct, health: label(figures.health) })}
    </Badge>
  );
}
