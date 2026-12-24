"use client";

/**
 * Practice migrations board (T-01-T52): the client organisations moving from Xero with their
 * stage, difference with Xero and readiness %; the stage chips (counts for the whole list) filter
 * the rows — a count drills to its batches; each row opens the organisation's wizard.
 */
import { Button, EmptyState } from "@numo9/ui";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { migrationsApi, STAGES, type Board, type Stage } from "./api";
import { mm } from "./messages";

const STAGE_LABELS = {
  draft: mm.draft,
  checked: mm.checked,
  mapped: mm.mapped,
  dry_run: mm.dry_run,
  importing: mm.importing,
  imported: mm.imported,
  finalised: mm.finalised,
  undone: mm.undone,
} as const;

export function MigrationsBoard({ practice }: { practice: string }) {
  const fm = useFormatMessage();
  const [board, setBoard] = useState<Board | null>(null);
  const [stage, setStage] = useState<Stage | "">("");

  useEffect(() => {
    void migrationsApi
      .board(practice, { stage })
      .then((answer) => answer.status === 200 && setBoard(answer.body))
      .catch(() => null);
  }, [practice, stage]);

  return (
    <section className="grid gap-4">
      <h1 className="text-xl font-semibold">{fm(mm.title)}</h1>
      <p>{fm(mm.intro)}</p>
      {board ? (
        <>
          <div className="flex flex-wrap gap-2" role="group" aria-label={fm(mm.stages)}>
            <Button
              size="sm"
              variant={stage === "" ? "primary" : "secondary"}
              aria-pressed={stage === ""}
              onClick={() => setStage("")}
            >
              {fm(mm.all, { count: board.counts.all ?? 0 })}
            </Button>
            {STAGES.filter((s) => (board.counts[s] ?? 0) > 0).map((s) => (
              <Button
                key={s}
                size="sm"
                variant={stage === s ? "primary" : "secondary"}
                aria-pressed={stage === s}
                onClick={() => setStage(s)}
              >
                {fm(mm.stageChip, { stage: fm(STAGE_LABELS[s]), count: board.counts[s] ?? 0 })}
              </Button>
            ))}
          </div>
          {board.results.length === 0 ? (
            <EmptyState title={fm(mm.empty)} />
          ) : (
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border text-xs text-fg-muted">
                    <th scope="col" className="py-2 pe-4 text-start font-semibold">
                      {fm(mm.colOrganisation)}
                    </th>
                    <th scope="col" className="py-2 pe-4 text-start font-semibold">
                      {fm(mm.colStage)}
                    </th>
                    <th scope="col" className="py-2 pe-4 text-start font-semibold">
                      {fm(mm.colConversion)}
                    </th>
                    <th scope="col" className="py-2 pe-4 text-end font-semibold">
                      {fm(mm.colDifference)}
                    </th>
                    <th scope="col" className="py-2 text-start font-semibold">
                      {fm(mm.colReadiness)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {board.results.map((row) => (
                    <tr key={row.batch} className="border-b border-border hover:bg-surface-muted">
                      <td className="py-2 pe-4">
                        <a
                          href={row.link}
                          className="font-semibold text-fg-link underline underline-offset-2"
                          aria-label={fm(mm.open, { name: row.organisation.name })}
                        >
                          {row.organisation.name}
                        </a>
                      </td>
                      <td className="py-2 pe-4">{fm(STAGE_LABELS[row.stage])}</td>
                      <td className="py-2 pe-4 tabular-nums">{row.conversion_date}</td>
                      <td className="py-2 pe-4 text-end tabular-nums">
                        {row.difference ?? fm(mm.noDifference)}
                      </td>
                      <td className="py-2">
                        <span className="flex items-center gap-2">
                          <span
                            role="progressbar"
                            aria-valuemin={0}
                            aria-valuemax={100}
                            aria-valuenow={row.readiness}
                            aria-label={fm(mm.readiness, { percent: row.readiness })}
                            className="h-2 w-28 overflow-hidden rounded-full bg-surface-muted"
                          >
                            <span
                              className="block h-full rounded-full bg-surface-accent"
                              style={{ width: `${Math.max(0, Math.min(100, row.readiness))}%` }}
                            />
                          </span>
                          <span className="tabular-nums">
                            {fm(mm.readiness, { percent: row.readiness })}
                          </span>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      ) : null}
    </section>
  );
}
