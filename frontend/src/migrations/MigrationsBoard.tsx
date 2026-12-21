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
                  <tr>
                    <th scope="col">{fm(mm.colOrganisation)}</th>
                    <th scope="col">{fm(mm.colStage)}</th>
                    <th scope="col">{fm(mm.colConversion)}</th>
                    <th scope="col">{fm(mm.colDifference)}</th>
                    <th scope="col">{fm(mm.colReadiness)}</th>
                  </tr>
                </thead>
                <tbody>
                  {board.results.map((row) => (
                    <tr key={row.batch}>
                      <td>
                        <a
                          href={row.link}
                          aria-label={fm(mm.open, { name: row.organisation.name })}
                        >
                          {row.organisation.name}
                        </a>
                      </td>
                      <td>{fm(STAGE_LABELS[row.stage])}</td>
                      <td>{row.conversion_date}</td>
                      <td>{row.difference ?? fm(mm.noDifference)}</td>
                      <td className="flex items-center gap-1">
                        <progress
                          max={100}
                          value={row.readiness}
                          aria-label={fm(mm.readiness, { percent: row.readiness })}
                        />
                        <span>{fm(mm.readiness, { percent: row.readiness })}</span>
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
