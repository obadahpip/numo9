"use client";

import { Badge, formatDate, formatDateTime } from "@numo9/ui";
import { useLocale } from "next-intl";

import type { AppLocale } from "@/i18n/locales";
import { useFormatMessage } from "@/i18n";

import type { Determination, History } from "./api";
import { cdm } from "./messages";

/**
 * The determination history (N-11-T10, wireframe n11-461 marker 8): latest first — outcome and
 * effective date, who confirmed it and when, the suggestion at the time (and whether the choice
 * differed), the type before, the reason. Never edited: a reassessment adds an entry. Above it,
 * the treatment in force today and a determination decided ahead.
 */
export function HistoryTimeline({ history }: { history: History }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const today = history.today;
  const upcoming = history.determinations.filter((d) => d.effective_from > today);
  return (
    <section aria-labelledby="classification-history" className="flex flex-col gap-3">
      <h2 id="classification-history" className="text-lg font-semibold text-fg">
        {fm(cdm.history)}
      </h2>
      <p className="text-sm text-fg">
        {fm(cdm.treatmentToday, {
          slip: history.treatment_today.slip,
          box: history.treatment_today.t4a_box,
        })}
      </p>
      {upcoming.map((d) => (
        <p key={d.assessment} className="text-sm text-fg">
          {fm(cdm.upcoming, {
            outcome: fm(cdm.outcome, { outcome: d.determination }),
            date: formatDate(d.effective_from, { locale }),
          })}
        </p>
      ))}
      {history.determinations.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(cdm.historyEmpty)}</p>
      ) : (
        <ol className="flex flex-col gap-3 border-l-2 border-border pl-4">
          {history.determinations.map((item) => (
            <Entry key={item.assessment} item={item} />
          ))}
        </ol>
      )}
      <p className="text-xs text-fg-muted">{history.guidance.reassess}</p>
    </section>
  );
}

function Entry({ item }: { item: Determination }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  return (
    <li className="flex flex-col gap-1" data-determination={item.assessment}>
      <h3 className="text-sm font-semibold text-fg">
        {fm(cdm.historyItem, {
          outcome: fm(cdm.outcome, { outcome: item.determination }),
          date: formatDate(item.effective_from, { locale }),
        })}
      </h3>
      <p className="text-xs text-fg-muted">
        {fm(cdm.historyMeta, {
          who: item.determined_by?.name ?? fm(cdm.someone),
          when: formatDateTime(item.determined_at, { locale }),
          suggestion: item.suggestion_label || fm(cdm.noSuggestion),
        })}
      </p>
      <p className="text-xs text-fg-muted">
        {fm(cdm.historyBefore, { type: item.previous_type || "none" })}
      </p>
      {item.differs_from_suggestion ? (
        <span>
          <Badge tone="warning">{fm(cdm.historyDiffers)}</Badge>
        </span>
      ) : null}
      <p className="text-sm text-fg">{item.reason}</p>
    </li>
  );
}
