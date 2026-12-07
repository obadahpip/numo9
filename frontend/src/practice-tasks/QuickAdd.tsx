"use client";

import { Button, formatDate, INPUT_BASE, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { refusal, tasksApi } from "./api";
import { m } from "./messages";
import { parseQuickDate } from "./quickDate";

const PRACTICE_ZONE = "America/Toronto";

export interface Client {
  id: string;
  name: string;
  time_zone: string;
}

/**
 * Quick-add (O-06-T09, wireframe o06-651): one line — the title with a natural due date read by
 * chrono-node in the chosen client's time zone (the practice's for its own tasks), previewed
 * before Enter; the task is the adder's ("My tasks"). `n` anywhere on the page (not while typing)
 * focuses it.
 */
export function QuickAdd({
  practice,
  clients,
  onAdded,
  now,
}: {
  practice: string;
  clients: Client[];
  onAdded: (title: string) => void;
  /** The clock (tests). */
  now?: () => Date;
}) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = { text: useId(), client: useId(), hint: useId(), preview: useId() };
  const input = useRef<HTMLInputElement>(null);
  const [text, setText] = useState("");
  const [client, setClient] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const zone = clients.find((c) => c.id === client)?.time_zone || PRACTICE_ZONE;
  const parsed = useMemo(
    () => parseQuickDate(text, { timeZone: zone, now: now?.(), locale }),
    [text, zone, now, locale],
  );

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      const typing =
        !!target &&
        typeof target.tagName === "string" &&
        (["INPUT", "SELECT", "TEXTAREA"].includes(target.tagName) || target.isContentEditable);
      if (event.key !== "n" || event.ctrlKey || event.metaKey || event.altKey || typing) return;
      if (document.querySelector("[role='dialog']")) return;
      event.preventDefault();
      input.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const submit = async () => {
    if (!parsed.title || busy) return;
    setBusy(true);
    setError("");
    const result = await tasksApi.create(practice, {
      title: parsed.title,
      organisation: client || null,
      due_date: parsed.due,
      assign_to_me: true,
    });
    setBusy(false);
    if (result.status === 201) {
      setText("");
      onAdded(parsed.title);
    } else setError(refusal(result) ?? t(m.failed));
  };

  return (
    <form
      className="flex flex-col gap-1 rounded-md border border-border p-3"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
      data-quick-add=""
    >
      <div className="flex flex-wrap items-end gap-2">
        <label
          className="flex min-w-64 flex-1 flex-col gap-1 text-sm font-semibold text-fg"
          htmlFor={ids.text}
        >
          {t(m.quickAdd)}
          <input
            ref={input}
            id={ids.text}
            className={`${INPUT_BASE} border-border`}
            value={text}
            autoComplete="off"
            aria-describedby={`${ids.preview} ${ids.hint}`}
            onChange={(event) => setText(event.target.value)}
          />
        </label>
        <label className="flex flex-col gap-1 text-sm font-semibold text-fg" htmlFor={ids.client}>
          {t(m.quickAddClient)}
          <select
            id={ids.client}
            className={`${INPUT_BASE} border-border`}
            value={client}
            onChange={(event) => setClient(event.target.value)}
          >
            <option value="">{t(m.practiceTask)}</option>
            {clients.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <Button type="submit" variant="primary" disabled={!parsed.title || busy}>
          {t(m.quickAddSubmit)}
        </Button>
      </div>
      <p id={ids.preview} className="text-sm font-semibold text-fg" aria-live="polite">
        {text.trim()
          ? parsed.due
            ? t(m.quickAddDue, { date: formatDate(parsed.due, { locale }), zone })
            : t(m.quickAddNoDue)
          : null}
      </p>
      <p id={ids.hint} className="text-xs text-fg-muted">
        {t(m.quickAddHint)}
      </p>
      {error ? (
        <p role="alert" className="text-sm font-medium text-fg-danger">
          {error}
        </p>
      ) : null}
    </form>
  );
}
