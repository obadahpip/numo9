"use client";

/**
 * Re-issue a stub after a correction (N-05-T10): **Re-issue…** opens a dialog asking why (at
 * least 10 characters); the server makes a new version from the figures as they stand now,
 * stamped "Re-issued — replaces version n", and keeps the old one. The screen then shows the new
 * version as being made ("v2 · re-issued" once ready). Refusals are shown as the server words
 * them.
 */
import { Button, Dialog } from "@numo9/ui";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { sm } from "./messages";
import { stubApi, type StubDetail } from "./stubApi";

const MIN_REASON = 10;

interface Props {
  org: string;
  stub: StubDetail;
  onDone: () => Promise<void> | void;
}

export function ReissueDialog({ org, stub, onDone }: Readonly<Props>) {
  const fm = useFormatMessage();
  const id = useId();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  if (!stub.can.reissue || !stub.is_current) return null;

  const submit = async () => {
    setBusy(true);
    setError("");
    const answer = await stubApi.reissue(org, stub.id, reason.trim());
    setBusy(false);
    if (answer.status === 202) {
      setOpen(false);
      setReason("");
      setDone(true);
      await onDone();
      return;
    }
    const detail = (answer.body as { detail?: string } | null)?.detail;
    setError(detail ?? fm(sm.reissueFailed));
  };

  return (
    <>
      <Button onClick={() => setOpen(true)} className="min-h-11">
        {fm(sm.reissue)}
      </Button>
      {done && (
        <p role="status" className="text-sm text-fg-muted">
          {fm(sm.reissueStarted, { version: stub.version + 1 })}
        </p>
      )}
      <Dialog
        open={open}
        onOpenChange={(next) => !busy && setOpen(next)}
        title={fm(sm.reissueTitle, { name: stub.worker.name, version: stub.version + 1 })}
        description={fm(sm.reissueHelp, { version: stub.version })}
        closeLabel={fm(sm.close)}
        dismissible={!busy}
        footer={
          <>
            <Button onClick={() => setOpen(false)} disabled={busy}>
              {fm(sm.cancel)}
            </Button>
            <Button
              variant="primary"
              disabled={busy || reason.trim().length < MIN_REASON}
              onClick={() => void submit()}
            >
              {fm(sm.reissueConfirm, { version: stub.version + 1 })}
            </Button>
          </>
        }
      >
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void submit();
          }}
          className="flex flex-col gap-2"
        >
          <label htmlFor={`${id}-reason`} className="text-sm font-medium text-fg">
            {fm(sm.reissueReason)}
          </label>
          <textarea
            id={`${id}-reason`}
            value={reason}
            aria-describedby={`${id}-hint`}
            onChange={(event) => setReason(event.target.value)}
            className="min-h-20 rounded-md border border-border bg-surface px-2 text-sm text-fg"
          />
          <p id={`${id}-hint`} className="text-xs text-fg-muted">
            {fm(sm.reissueHint, { min: MIN_REASON })}
          </p>
          {error && (
            <p role="alert" className="text-sm font-medium text-fg-danger">
              {error}
            </p>
          )}
        </form>
      </Dialog>
    </>
  );
}
