"use client";

/**
 * Shared pieces of the console's CRA payroll tables (N-12-T14): the status chip (tone + text,
 * never colour alone), the row-level validation report table and date formatting.
 */
import { Badge, type BadgeTone } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useId } from "react";

import { useFormatMessage } from "@/i18n";

import type { EditionStatus, EditionSummary, RowProblem } from "./api";
import { em } from "./messages";

const TONES: Record<EditionStatus, BadgeTone> = {
  draft: "warning",
  validated: "info",
  active: "success",
  superseded: "neutral",
};

export function EditionStatusChip({
  edition,
}: {
  edition: Pick<EditionSummary, "status" | "status_label">;
}) {
  return (
    <Badge tone={TONES[edition.status]} dot data-status={edition.status}>
      {edition.status_label}
    </Badge>
  );
}

/** `2026-07-01` → "July 1, 2026" in the reader's locale (calendar day, no time zone shift). */
export function useDay(): (value: string) => string {
  const locale = useLocale();
  return (value: string) =>
    new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).format(
      new Date(`${value.slice(0, 10)}T00:00:00Z`),
    );
}

/** The day before `value` (effective_until is exclusive; people read the last day). */
export function dayBefore(value: string): string {
  const day = new Date(`${value}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() - 1);
  return day.toISOString().slice(0, 10);
}

/** "From July 1, 2026", "January 1, 2026 to June 30, 2026", planned or replaced. */
export function useInForce(): (edition: EditionSummary) => string {
  const fm = useFormatMessage();
  const day = useDay();
  return (edition) => {
    if (edition.status === "draft" || edition.status === "validated") {
      return fm(em.notInForce, { from: day(edition.effective_from) });
    }
    if (edition.effective_until === null)
      return fm(em.fromDate, { from: day(edition.effective_from) });
    if (edition.effective_until <= edition.effective_from) return fm(em.replaced);
    return fm(em.period, {
      from: day(edition.effective_from),
      until: day(dayBefore(edition.effective_until)),
    });
  };
}

/** Validation report: sheet, row, field and what to fix, one line per problem. */
export function ReportTable({ problems }: { problems: RowProblem[] }) {
  const fm = useFormatMessage();
  const id = useId();
  return (
    <section
      aria-labelledby={`${id}-title`}
      className="flex flex-col gap-2"
      data-validation-report=""
    >
      <h2 id={`${id}-title`} className="text-lg font-semibold text-fg">
        {fm(em.reportTitle)}
      </h2>
      {problems.length === 0 ? (
        <p className="text-sm text-fg-success">{fm(em.reportClean)}</p>
      ) : (
        <>
          <p className="text-sm font-semibold text-fg-danger">
            {fm(em.reportSummary, { count: problems.length })}
          </p>
          <div className="overflow-x-auto rounded-lg border border-border">
            <table className="w-full text-start text-sm">
              <thead className="bg-surface-muted text-fg-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 text-start font-semibold">
                    {fm(em.colSheet)}
                  </th>
                  <th scope="col" className="px-3 py-2 text-end font-semibold">
                    {fm(em.colRow)}
                  </th>
                  <th scope="col" className="px-3 py-2 text-start font-semibold">
                    {fm(em.colField)}
                  </th>
                  <th scope="col" className="px-3 py-2 text-start font-semibold">
                    {fm(em.colError)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {problems.map((problem, index) => (
                  <tr
                    key={`${problem.sheet}-${problem.row ?? "x"}-${problem.field}-${index}`}
                    className="border-t border-border"
                    data-problem={problem.code}
                  >
                    <td className="px-3 py-2 font-mono">{problem.sheet}</td>
                    <td className="px-3 py-2 text-end tabular-nums">
                      {problem.row ?? fm(em.noRow)}
                    </td>
                    <td className="px-3 py-2 font-mono">{problem.field}</td>
                    <td className="px-3 py-2 text-fg">{problem.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
