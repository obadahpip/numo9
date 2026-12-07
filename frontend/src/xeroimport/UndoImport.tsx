"use client";

/** Undo an import before it is finalised (T-01-T48): a reason, then everything it wrote is
 * reversed or removed; disabled once the batch is finalised. */
import { Button, Input } from "@numo9/ui";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { xeroImportApi, type Batch } from "./api";
import { um } from "./undoMessages";

export function UndoImport({
  org,
  batch,
  onUndone,
}: {
  org: string;
  batch: Batch;
  onUndone?: () => void;
}) {
  const fm = useFormatMessage();
  const reasonId = useId();
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const finalised = batch.status === "finalised";

  const undo = async () => {
    setBusy(true);
    const answer = await xeroImportApi.undo(org, batch.id, reason).catch(() => null);
    setBusy(false);
    if (answer?.status === 200) {
      setNote(fm(um.done));
      onUndone?.();
    } else {
      setNote(
        fm(um.refused, { reason: answer && "detail" in answer.body ? answer.body.detail : "" }),
      );
    }
  };

  return (
    <section
      className="grid gap-2 rounded border border-border p-3"
      aria-labelledby={`${reasonId}-title`}
    >
      <h3 id={`${reasonId}-title`} className="font-semibold">
        {fm(um.title)}
      </h3>
      <p className="text-sm">{fm(finalised ? um.finalised : um.explain)}</p>
      <label htmlFor={reasonId}>{fm(um.reason)}</label>
      <Input
        id={reasonId}
        value={reason}
        disabled={finalised}
        onChange={(e) => setReason(e.target.value)}
      />
      <div>
        <Button
          variant="secondary"
          onClick={() => void undo()}
          loading={busy}
          disabled={finalised || !reason.trim()}
        >
          {fm(um.confirm)}
        </Button>
      </div>
      {note ? <p role="status">{note}</p> : null}
    </section>
  );
}
