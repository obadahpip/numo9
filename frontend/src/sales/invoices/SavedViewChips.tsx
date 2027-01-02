"use client";

/**
 * Saved view chips of the invoices list (D-09-T09): one chip per saved view (pressed when it is
 * the one applied), "Save view" to name the current state, and — on the applied view — "Update
 * view" when the list has changed since, and "Delete view". Personal views on the server
 * (D-09-T03): they follow the person to another browser.
 */
import { Button, Input } from "@numo9/ui";
import { useId, useState, type FormEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { ilm } from "./listMessages";
import type { ListView } from "./savedViews";

export interface SavedViewChipsProps {
  views: ListView[];
  activeId: string | null;
  modified: boolean;
  onApply: (view: ListView) => void;
  /** Resolves to an error message to show, or null when saved. */
  onSave: (name: string) => Promise<string | null>;
  onUpdate: () => void;
  onDelete: (view: ListView) => void;
}

export function SavedViewChips({
  views,
  activeId,
  modified,
  onApply,
  onSave,
  onUpdate,
  onDelete,
}: Readonly<SavedViewChipsProps>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const active = views.find((view) => view.id === activeId) ?? null;

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) return;
    const problem = await onSave(name.trim());
    setError(problem);
    if (!problem) {
      setNaming(false);
      setName("");
    }
  };

  return (
    <div className="flex flex-wrap items-center gap-2" data-saved-views="">
      <div role="group" aria-label={fm(ilm.savedViews)} className="flex flex-wrap gap-2">
        {views.map((view) => (
          <button
            key={view.id}
            type="button"
            aria-pressed={view.id === activeId}
            onClick={() => onApply(view)}
            className={`n9-press inline-flex min-h-8 items-center rounded-full border px-3.5 text-sm font-medium ${
              view.id === activeId
                ? "border-tone-line bg-tone-note text-tone-ink"
                : "border-border bg-surface text-fg hover:border-tone-line"
            }`}
          >
            {view.name}
          </button>
        ))}
      </div>
      {active && modified ? (
        <Button size="sm" variant="ghost" onClick={onUpdate}>
          {fm(ilm.updateView, { name: active.name })}
        </Button>
      ) : null}
      {active ? (
        <Button size="sm" variant="ghost" onClick={() => onDelete(active)}>
          {fm(ilm.deleteView, { name: active.name })}
        </Button>
      ) : null}
      {naming ? (
        <form className="flex flex-wrap items-center gap-2" onSubmit={(e) => void submit(e)}>
          <label htmlFor={`${ids}-name`} className="sr-only">
            {fm(ilm.viewName)}
          </label>
          <Input
            id={`${ids}-name`}
            value={name}
            maxLength={80}
            placeholder={fm(ilm.viewName)}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? `${ids}-error` : undefined}
            onChange={(event) => setName(event.target.value)}
            autoFocus
          />
          <Button size="sm" type="submit">
            {fm(ilm.saveViewConfirm)}
          </Button>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => {
              setNaming(false);
              setError(null);
            }}
          >
            {fm(ilm.cancel)}
          </Button>
          {error ? (
            <p id={`${ids}-error`} role="alert" className="text-sm text-fg-danger">
              {error}
            </p>
          ) : null}
        </form>
      ) : (
        <Button size="sm" variant="ghost" onClick={() => setNaming(true)}>
          {fm(ilm.saveView)}
        </Button>
      )}
    </div>
  );
}
