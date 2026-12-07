"use client";

/**
 * Finalise (T-01-T49, wireframe 707): the checklist (difference 0.00, no rejects, every decision
 * made, GIFI mapped), the organisation's name typed to confirm, then the lock dates set.
 */
import { Button, Input } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { xeroImportApi, type Batch, type FinaliseChecklist } from "./api";
import { fnm } from "./finaliseMessages";

export function FinaliseStep({
  org,
  batch,
  reload,
}: {
  org: string;
  batch: Batch;
  reload?: () => void;
}) {
  const fm = useFormatMessage();
  const inputId = useId();
  const [checklist, setChecklist] = useState<FinaliseChecklist | null>(null);
  const [typed, setTyped] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const answer = await xeroImportApi.finaliseChecklist(org, batch.id).catch(() => null);
    if (answer?.status === 200) setChecklist(answer.body);
  }, [org, batch.id]);

  useEffect(() => {
    void load();
  }, [load]);

  const name = checklist?.organisation ?? "";
  const matches = typed.trim().toLowerCase() === name.trim().toLowerCase() && name !== "";

  const finalise = async () => {
    setBusy(true);
    const answer = await xeroImportApi.finalise(org, batch.id, typed).catch(() => null);
    setBusy(false);
    if (answer?.status === 200 && "locks" in answer.body) {
      setNote(fm(fnm.done, { date: answer.body.lock_date, modules: answer.body.locks.join(", ") }));
      reload?.();
    } else {
      setNote(
        fm(fnm.refused, { reason: answer && "detail" in answer.body ? answer.body.detail : "" }),
      );
    }
    await load();
  };

  const done = checklist?.finalise;
  return (
    <section className="grid gap-3">
      <h3 className="font-semibold">{fm(fnm.checklist)}</h3>
      <ul>
        {(checklist?.items ?? []).map((item) => (
          <li key={item.code} data-ok={item.ok ? "yes" : "no"}>
            {fm(item.ok ? fnm.ok : fnm.notOk, { message: item.message })}
          </li>
        ))}
      </ul>
      {done ? (
        <p role="status">
          {fm(fnm.done, { date: done.lock_date, modules: done.locks.join(", ") })}
        </p>
      ) : (
        <>
          <p className="text-sm">{fm(fnm.explain)}</p>
          <label htmlFor={inputId}>{fm(fnm.confirmLabel, { name })}</label>
          <Input id={inputId} value={typed} onChange={(e) => setTyped(e.target.value)} />
          <div>
            <Button
              onClick={() => void finalise()}
              loading={busy}
              disabled={!checklist?.ready || !matches}
            >
              {fm(fnm.button)}
            </Button>
          </div>
        </>
      )}
      {note ? <p role="alert">{note}</p> : null}
    </section>
  );
}
