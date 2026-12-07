"use client";

/**
 * The message composer (O-05-T10): a text area, files attached through the A-06 upload flow
 * (`uploadFile`: type and 25 MB checked first, progress, virus scan by the server), and Send.
 * `onSend(body, attachmentIds)` resolves `true` when the message went out (the form clears).
 */
import { Button, CloseIcon } from "@numo9/ui";
import { useId, useState, type FormEvent, type ReactNode } from "react";

import { uploadFile } from "@/files/upload";
import { useFormatMessage } from "@/i18n";

import { pc } from "./messages";

interface Attached {
  id: string;
  name: string;
}

export function Composer({
  org,
  submitLabel,
  onSend,
  before,
  disabled = false,
}: {
  org: string;
  submitLabel: string;
  onSend: (body: string, attachments: string[]) => Promise<boolean>;
  before?: ReactNode;
  disabled?: boolean;
}) {
  const fm = useFormatMessage();
  const id = useId();
  const [body, setBody] = useState("");
  const [files, setFiles] = useState<Attached[]>([]);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  async function attach(list: FileList | null) {
    for (const file of Array.from(list ?? [])) {
      const result = await uploadFile(org, file, (state) => {
        if (state.kind === "uploading") {
          setNote(fm(pc.uploading, { name: file.name, percent: state.percent }));
        }
      });
      if (result.kind === "done") {
        setFiles((current) => [...current, { id: result.document.id, name: file.name }]);
        setNote(fm(pc.attached, { name: file.name }));
      } else if (result.kind === "refused") {
        setNote(
          fm(result.reason === "size" ? pc.refusedSize : pc.refusedType, { name: file.name }),
        );
      } else if (result.kind === "failed") {
        setNote(result.message || fm(pc.uploadFailed, { name: file.name }));
      }
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    const ok = await onSend(
      body,
      files.map((f) => f.id),
    );
    setBusy(false);
    if (ok) {
      setBody("");
      setFiles([]);
      setNote(fm(pc.sent));
    } else {
      setNote(fm(pc.sendFailed));
    }
  }

  return (
    <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-2">
      {before}
      <label htmlFor={`${id}-body`} className="text-sm font-medium">
        {fm(pc.body)}
      </label>
      <textarea
        id={`${id}-body`}
        value={body}
        onChange={(event) => setBody(event.target.value)}
        rows={3}
        maxLength={10000}
        required
        className="w-full rounded-md border border-border-strong p-2 text-base"
      />
      {files.length ? (
        <ul className="flex flex-wrap gap-2 text-sm">
          {files.map((file) => (
            <li
              key={file.id}
              className="flex items-center gap-1 rounded-full border border-border px-2"
            >
              {file.name}
              <button
                type="button"
                className="min-h-touch-target min-w-touch-target underline"
                aria-label={fm(pc.remove, { name: file.name })}
                onClick={() => setFiles((current) => current.filter((f) => f.id !== file.id))}
              >
                <CloseIcon />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex min-h-touch-target cursor-pointer items-center rounded-md border border-border-strong px-3 text-sm">
          {fm(pc.attach)}
          <input
            type="file"
            className="sr-only"
            onChange={(event) => void attach(event.target.files)}
          />
        </label>
        <Button
          type="submit"
          variant="primary"
          disabled={busy || disabled}
          className="min-h-touch-target"
        >
          {submitLabel}
        </Button>
      </div>
      <p role="status" className="text-sm text-fg-muted">
        {note}
      </p>
    </form>
  );
}
