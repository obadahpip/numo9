"use client";

/**
 * MaskedField (M-01-T13, wireframe m01-303): a sensitive value — SIN, bank account — shown masked
 * (`*** *** 286`, `•••• 4521`) with a Reveal button. The component is presentational: the app
 * fetches the clear value (permission + password confirmed in the last 5 minutes + audited) in
 * `onReveal` and returns it, or `null` when it couldn't (the app shows its own dialog / error).
 *
 * - **masked** — the mask; screen readers hear "<label>, masked, ends in 286"; copying is blocked
 *   (copy / cut events and the context menu do nothing; `user-select: none`);
 * - **revealing** — the button says so and is busy;
 * - **revealed** — the clear value (copy allowed) with a 60-second countdown (bar + "Hide · 0:47")
 *   and a polite announcement; it re-masks at 0 or on Hide (and when the value changes);
 * - **no permission** — no Reveal button (`canReveal={false}`);
 * - **empty** — the empty text and an optional Add action;
 * - **error** — `error` shows under the field (e.g. a failed reveal or an invalid SIN).
 */
import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";

import { cn } from "../primitives/cn";

export interface MaskedFieldLabels {
  /** The field's name, e.g. "SIN". */
  label: string;
  reveal: string;
  revealing: string;
  /** "Hide · {time}" — the countdown text, e.g. `(time) => \`Hide · ${time}\``. */
  hide: (time: string) => string;
  /** Accessible description while masked, e.g. "SIN, masked, ends in 286". */
  maskedDescription: (lastDigits: string) => string;
  /** Live announcement when revealed, e.g. "SIN shown for 60 seconds". */
  revealedAnnouncement: (seconds: number) => string;
  /** Live announcement when masked again. */
  remasked: string;
  empty: string;
  add?: string;
}

export interface MaskedFieldProps {
  /** The masked text from the server (`*** *** 286`); empty when there is no value. */
  masked: string;
  labels: MaskedFieldLabels;
  /** Fetch the clear value; `null` when it can't be shown (the app explains why). */
  onReveal?: () => Promise<string | null>;
  canReveal?: boolean;
  /** Seconds before re-masking (60). */
  seconds?: number;
  onAdd?: () => void;
  error?: ReactNode;
  className?: string;
}

function lastDigits(masked: string): string {
  const match = /(\d+)\s*$/.exec(masked);
  return match?.[1] ?? "";
}

function clock(seconds: number): string {
  const s = Math.max(0, seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function MaskedField({
  masked,
  labels,
  onReveal,
  canReveal = true,
  seconds = 60,
  onAdd,
  error,
  className,
}: Readonly<MaskedFieldProps>) {
  const id = useId();
  const [clear, setClear] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [left, setLeft] = useState(0);
  const [announcement, setAnnouncement] = useState("");
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const stop = useCallback(
    (announce = true) => {
      if (timer.current) clearInterval(timer.current);
      timer.current = null;
      setClear(null);
      setLeft(0);
      if (announce) setAnnouncement(labels.remasked);
    },
    [labels.remasked],
  );

  useEffect(() => () => stop(false), [stop]);
  useEffect(() => stop(false), [masked, stop]);

  useEffect(() => {
    if (clear !== null && left <= 0) stop();
  }, [clear, left, stop]);

  const reveal = async () => {
    if (!onReveal || busy) return;
    setBusy(true);
    const value = await onReveal();
    setBusy(false);
    if (value === null) return;
    setClear(value);
    setLeft(seconds);
    setAnnouncement(labels.revealedAnnouncement(seconds));
    if (timer.current) clearInterval(timer.current);
    timer.current = setInterval(() => setLeft((n) => n - 1), 1000);
  };

  const revealed = clear !== null;
  const blockCopy = (event: { preventDefault: () => void }) => {
    if (!revealed) event.preventDefault();
  };
  const descriptionId = `${id}-description`;
  const errorId = `${id}-error`;

  if (!masked && !revealed) {
    return (
      <div className={cn("flex flex-col gap-1", className)} data-masked-field="empty">
        <div className="flex min-h-11 items-center justify-between gap-3 rounded-md border border-border bg-surface-muted px-3">
          <span className="text-sm text-fg-muted">{labels.empty}</span>
          {onAdd && labels.add ? (
            <button type="button" className="text-sm font-semibold text-fg-link" onClick={onAdd}>
              {labels.add}
            </button>
          ) : null}
        </div>
        {error ? (
          <p id={errorId} className="text-sm font-medium text-fg-danger">
            {error}
          </p>
        ) : null}
      </div>
    );
  }

  return (
    <div
      className={cn("flex flex-col gap-1", className)}
      data-masked-field={revealed ? "revealed" : "masked"}
    >
      <div
        className={cn(
          "relative flex min-h-11 items-center justify-between gap-3 rounded-md border px-3",
          error ? "border-border-danger" : "border-border-strong",
          revealed ? "bg-surface" : "bg-surface-muted",
        )}
      >
        <span
          aria-describedby={[descriptionId, error ? errorId : ""].filter(Boolean).join(" ")}
          className={cn("font-mono text-sm tabular-nums text-fg", !revealed && "select-none")}
          onCopy={blockCopy}
          onCut={blockCopy}
          onContextMenu={blockCopy}
          data-value=""
        >
          {revealed ? clear : masked}
        </span>
        <span id={descriptionId} className="sr-only">
          {revealed ? labels.label : labels.maskedDescription(lastDigits(masked))}
        </span>
        {revealed ? (
          <button
            type="button"
            className="text-sm font-semibold text-fg-link"
            onClick={() => stop()}
            data-hide=""
          >
            {labels.hide(clock(left))}
          </button>
        ) : canReveal && onReveal ? (
          <button
            type="button"
            className="text-sm font-semibold text-fg-link disabled:text-fg-muted"
            onClick={() => void reveal()}
            disabled={busy}
            aria-busy={busy || undefined}
            aria-label={`${busy ? labels.revealing : labels.reveal} — ${labels.label}`}
            data-reveal=""
          >
            {busy ? labels.revealing : labels.reveal}
          </button>
        ) : null}
        {revealed ? (
          <span
            aria-hidden="true"
            className="absolute bottom-0 start-0 h-0.5 bg-surface-accent transition-[width]"
            style={{ width: `${(100 * left) / seconds}%` }}
            data-countdown=""
          />
        ) : null}
      </div>
      {error ? (
        <p id={errorId} className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
      <span role="status" aria-live="polite" className="sr-only">
        {announcement}
      </span>
    </div>
  );
}
