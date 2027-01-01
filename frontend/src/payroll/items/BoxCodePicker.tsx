"use client";

/**
 * T4 / T4A / RL-1 box and code picker (N-03-T13, wireframe n03-491): a dialog with slip tabs, a
 * search field (box number or words, in the user's language — the server searches English and
 * French) and a listbox of the matching boxes and other-information codes with their
 * descriptions and the box that already includes them. ↑ / ↓ move, Enter chooses, Esc closes.
 * "Not reported on a slip" is an explicit choice (offered when `allowNotReported`).
 */
import { Dialog } from "@numo9/ui";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { itemsApi, type BoxCode, type Slip } from "./itemsApi";
import { im } from "./messages";

interface Props {
  org: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** The slips offered as tabs (the first is selected). */
  slips: Slip[];
  /** Only boxes, or only other-information codes (T4). */
  kind?: "box" | "code";
  allowNotReported?: boolean;
  /** `null` = not reported. */
  onPick: (choice: BoxCode | null) => void;
}

export function BoxCodePicker({
  org,
  open,
  onOpenChange,
  slips,
  kind,
  allowNotReported = false,
  onPick,
}: Readonly<Props>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [slip, setSlip] = useState<Slip>(slips[0] ?? "T4");
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<BoxCode[]>([]);
  const [active, setActive] = useState(0);

  useEffect(() => {
    if (!open) return;
    let live = true;
    void itemsApi.boxCodes(org, query.trim(), slip).then((r) => {
      if (!live) return;
      const found = r.status === 200 ? r.body.results : [];
      setRows(kind ? found.filter((row) => row.kind === kind) : found);
      setActive(0);
    });
    return () => {
      live = false;
    };
  }, [org, query, slip, kind, open]);

  const choose = (row: BoxCode | null) => {
    onPick(row);
    onOpenChange(false);
  };
  const count = rows.length + (allowNotReported ? 1 : 0);
  const onKey = (event: React.KeyboardEvent) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((n) => Math.min(n + 1, Math.max(count - 1, 0)));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((n) => Math.max(n - 1, 0));
    } else if (event.key === "Enter") {
      event.preventDefault();
      if (active < rows.length) choose(rows[active] ?? null);
      else if (allowNotReported) choose(null);
    }
  };
  const codes = rows.filter((row) => row.kind === "code");
  const boxes = rows.filter((row) => row.kind === "box");
  const option = (row: BoxCode) => {
    const index = rows.indexOf(row);
    return (
      <li
        key={`${row.slip}-${row.code}`}
        id={`${ids}-opt-${index}`}
        role="option"
        aria-selected={index === active}
        onClick={() => choose(row)}
        onMouseMove={() => setActive(index)}
        className={`flex cursor-pointer gap-3 rounded-md border p-2 ${
          index === active ? "border-tone-line bg-tone-tint" : "border-border"
        }`}
      >
        <span className="w-10 shrink-0 text-base font-bold text-fg">{row.code}</span>
        <span className="flex flex-col">
          <span className="text-sm font-semibold text-fg">{row.title}</span>
          <span className="text-xs text-fg-muted">
            {[row.description, row.included_in && fm(im.pickerIncluded, { box: row.included_in })]
              .filter(Boolean)
              .join(" · ")}
          </span>
        </span>
      </li>
    );
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={fm(im.pickerTitle)}
      description={fm(im.pickerHelp)}
      closeLabel={fm(im.close)}
    >
      <div className="flex flex-col gap-3" data-box-code-picker="">
        {slips.length > 1 && (
          <div role="tablist" aria-label={fm(im.pickerSlips)} className="flex gap-2">
            {slips.map((s) => (
              <button
                key={s}
                type="button"
                role="tab"
                aria-selected={slip === s}
                onClick={() => setSlip(s)}
                className={`min-h-11 rounded-full border px-4 text-sm font-semibold ${
                  slip === s
                    ? "border-tone-line bg-tone-note text-tone-ink"
                    : "border-border text-fg"
                }`}
              >
                {fm(im.pickerSlip, { slip: s })}
              </button>
            ))}
          </div>
        )}
        <label className="flex flex-col gap-1 text-sm text-fg" htmlFor={`${ids}-q`}>
          {fm(im.pickerSearch)}
          <input
            id={`${ids}-q`}
            role="combobox"
            aria-expanded="true"
            aria-controls={`${ids}-list`}
            aria-activedescendant={count ? `${ids}-opt-${active}` : undefined}
            autoComplete="off"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={onKey}
            className="min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg"
          />
        </label>
        <ul
          id={`${ids}-list`}
          role="listbox"
          aria-label={fm(im.pickerTitle)}
          className="flex max-h-96 flex-col gap-2 overflow-y-auto"
        >
          {codes.length > 0 && (
            <li role="presentation" className="text-xs font-semibold text-fg-muted">
              {fm(im.pickerCodes)}
            </li>
          )}
          {codes.map(option)}
          {boxes.length > 0 && (
            <li role="presentation" className="text-xs font-semibold text-fg-muted">
              {fm(im.pickerBoxes)}
            </li>
          )}
          {boxes.map(option)}
          {rows.length === 0 && query.trim() && (
            <li role="presentation" className="text-sm text-fg-muted">
              {fm(im.pickerEmpty, { query: query.trim() })}
            </li>
          )}
          {allowNotReported && (
            <li
              id={`${ids}-opt-${rows.length}`}
              role="option"
              aria-selected={active === rows.length}
              onClick={() => choose(null)}
              className={`cursor-pointer rounded-md border border-dashed p-2 text-sm font-semibold text-fg ${
                active === rows.length ? "border-tone-line bg-tone-tint" : "border-border"
              }`}
            >
              {fm(im.pickerNotReported)}
            </li>
          )}
        </ul>
      </div>
    </Dialog>
  );
}
