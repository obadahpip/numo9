"use client";

import { formatDate, formatDateTime } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import { classificationApi, classificationUrl, type History } from "./api";
import { ClassificationBadge } from "./ClassificationBadge";
import { cbm, cdm } from "./messages";

/**
 * The classification badge in the worker profile header (N-11-T10, wireframe n11-462 markers 5
 * and 6): the badge next to the status chip, "View determination" (Alt+C) to the classification
 * page, and a disclosure with who confirmed, when, the suggestion at the time, the type before
 * and the year-to-date note. Nothing is shown without access (403 / 402) or without a badge
 * (an employee never assessed).
 */
export function ProfileClassification({
  org,
  workerId,
  navigate = (href) => window.location.assign(href),
}: {
  org: string;
  workerId: string;
  navigate?: (href: string) => void;
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [history, setHistory] = useState<History | null>(null);
  const href = classificationUrl(org, workerId);

  useEffect(() => {
    let cancelled = false;
    void classificationApi.history(org, workerId).then((result) => {
      if (!cancelled && result.status === 200) setHistory(result.body);
    });
    return () => {
      cancelled = true;
    };
  }, [org, workerId]);

  useEffect(() => {
    if (!history) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.altKey && event.key.toLowerCase() === "c") {
        event.preventDefault();
        navigate(href);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [history, href, navigate]);

  if (!history?.badge) return null;
  const latest = history.determinations[0];
  return (
    <span className="flex flex-wrap items-center gap-2" data-profile-classification="">
      <ClassificationBadge badge={history.badge} />
      <Link href={href} className="text-sm text-fg underline" aria-keyshortcuts="Alt+C">
        {fm(cbm.viewDetermination)}
      </Link>
      {latest ? (
        <details className="text-sm">
          <summary className="cursor-pointer text-fg-muted">{fm(cbm.details)}</summary>
          <div className="mt-1 flex flex-col gap-1 rounded-md border border-border bg-surface p-2">
            <p>
              {fm(cdm.historyItem, {
                outcome: fm(cdm.outcome, { outcome: latest.determination }),
                date: formatDate(latest.effective_from, { locale }),
              })}
            </p>
            <p className="text-fg-muted">
              {fm(cdm.historyMeta, {
                who: latest.determined_by?.name ?? fm(cdm.someone),
                when: formatDateTime(latest.determined_at, { locale }),
                suggestion: latest.suggestion_label || fm(cdm.noSuggestion),
              })}
            </p>
            <p className="text-fg-muted">
              {fm(cdm.historyBefore, { type: latest.previous_type || "none" })}
            </p>
            <p className="text-fg-muted">{history.guidance.ytd_kept}</p>
          </div>
        </details>
      ) : null}
    </span>
  );
}
