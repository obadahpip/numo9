"use client";

import { Button, Dialog, INPUT_BASE } from "@numo9/ui";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { m } from "./messages";

/** A dialog asking for one required text (reject comment, N/A reason, cancel reason). */
export function ReasonDialog({
  title,
  label,
  confirm,
  danger = false,
  error,
  onConfirm,
  onClose,
}: {
  title: string;
  label: string;
  confirm: string;
  danger?: boolean;
  error?: string;
  onConfirm: (text: string) => void;
  onClose: () => void;
}) {
  const t = useFormatMessage();
  const id = useId();
  const [text, setText] = useState("");
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={title}
      closeLabel={t(m.close)}
      size="md"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t(m.keep)}
          </Button>
          <Button
            variant={danger ? "danger" : "primary"}
            disabled={!text.trim()}
            onClick={() => onConfirm(text.trim())}
          >
            {confirm}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-2">
        <label htmlFor={`${id}-text`} className="text-sm font-semibold text-fg">
          {label}
        </label>
        <textarea
          id={`${id}-text`}
          rows={3}
          maxLength={1000}
          className={`${INPUT_BASE} border-border py-2`}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        {error ? (
          <p role="alert" className="text-sm font-medium text-fg-danger">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
