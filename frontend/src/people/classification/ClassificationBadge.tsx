"use client";

import { Badge as Chip, formatDate, type BadgeTone } from "@numo9/ui";
import { useLocale } from "next-intl";

import type { AppLocale } from "@/i18n/locales";
import { useFormatMessage } from "@/i18n";

import type { Badge, BadgeState } from "./api";
import { cbm } from "./messages";

const TONES: Record<BadgeState, BadgeTone> = {
  undecided: "neutral",
  in_progress: "info",
  employee: "success",
  contractor: "success",
  needs_review: "warning",
};

/**
 * The classification badge (N-11-T10, wireframe n11-462): icon + word for every state (never
 * colour alone) — Undecided, In progress n of m, Employee / Contractor · confirmed <date>, Needs
 * review — with a full screen-reader name ("Classification: contractor, confirmed 1 Jul 2026").
 */
export function ClassificationBadge({ badge }: { badge: Badge }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const values = {
    state: badge.state,
    answered: badge.answered,
    total: badge.total,
    date: badge.effective_from ? formatDate(badge.effective_from, { locale }) : "",
  };
  return (
    <Chip
      tone={TONES[badge.state]}
      aria-label={fm(cbm.badgeLabel, values)}
      data-classification-badge={badge.state}
    >
      <span aria-hidden="true">{fm(cbm.badge, values)}</span>
    </Chip>
  );
}
