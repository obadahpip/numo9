"use client";

/**
 * Formula bar (L-01-T07): the name box (active cell or range), `fx` and the active cell's full
 * content. Typing a function name lists the matching functions ("=SU" → SUM, SUMIF) — ↑ ↓ choose,
 * Tab / Enter insert "NAME(", Esc closes; inside a call the signature shows with the current
 * argument marked and explained. The bar edits the same cell as the grid (one edit state); its
 * hints also follow an edit typed in the cell.
 */
import { useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { formulaContext, functionDoc, suggest, type FunctionDoc } from "./engine/catalogue";
import { sm } from "./messages";

export type CommitMove = "down" | "up" | "right" | "left" | null;

export interface FormulaBarProps {
  /** "B3" or "B3:D9". */
  address: string;
  /** The text shown: the edit's text while editing, else the active cell's content. */
  value: string;
  editing: boolean;
  readOnly?: boolean;
  /** The bar has the caret (the edit started or moved here). */
  onStart: () => void;
  onChange: (text: string) => void;
  onCommit: (move: CommitMove) => void;
  onCancel: () => void;
}

/** Punctuation of a signature and the formula-bar symbol (not words: the same in every language). */
const PUNCT = { open: "(", close: ")", comma: ", ", more: ", …", fx: "fx" } as const;

function Signature({ doc, arg }: { doc: FunctionDoc; arg: number }) {
  const fm = useFormatMessage();
  const last = doc.args.length - 1;
  const current = doc.args[last]?.repeat ? Math.min(arg, last) : arg;
  return (
    <span className="font-mono">
      {doc.name}
      {PUNCT.open}
      {doc.args.map((a, i) => {
        const name = a.optional ? `[${fm(a.name)}]` : fm(a.name);
        return (
          <span key={i}>
            {i > 0 ? PUNCT.comma : null}
            {i === current ? (
              <mark className="rounded-xs bg-surface-accent px-0.5 text-fg-on-accent">{name}</mark>
            ) : (
              name
            )}
            {a.repeat ? PUNCT.more : null}
          </span>
        );
      })}
      {PUNCT.close}
    </span>
  );
}

export function FormulaBar({
  address,
  value,
  editing,
  readOnly = false,
  onStart,
  onChange,
  onCommit,
  onCancel,
}: FormulaBarProps) {
  const fm = useFormatMessage();
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const [caret, setCaret] = useState<number | null>(null);
  const [highlight, setHighlight] = useState(0);
  const [closed, setClosed] = useState(false);
  const pendingCaret = useRef<number | null>(null);
  useLayoutEffect(() => {
    if (pendingCaret.current !== null) {
      input.current?.setSelectionRange(pendingCaret.current, pendingCaret.current);
      pendingCaret.current = null;
    }
  });

  const at = caret ?? value.length;
  const context = editing ? formulaContext(value, at) : {};
  const suggestions = context.prefix && !closed ? suggest(context.prefix.text) : [];
  const open = suggestions.length > 0;
  const doc = context.call ? functionDoc(context.call.name) : undefined;
  const current =
    doc && context.call ? doc.args[Math.min(context.call.arg, doc.args.length - 1)] : undefined;
  const listId = `${id}-functions`;
  const hintId = `${id}-hint`;

  const insert = (chosen: FunctionDoc) => {
    if (!context.prefix) return;
    const start = context.prefix.start;
    const next = `${value.slice(0, start)}${chosen.name}(${value.slice(at)}`;
    const position = start + chosen.name.length + 1;
    onChange(next);
    setCaret(position);
    setHighlight(0);
    pendingCaret.current = position;
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (open && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      setHighlight((h) => (h + step + suggestions.length) % suggestions.length);
      return;
    }
    if (open && (event.key === "Tab" || event.key === "Enter")) {
      event.preventDefault();
      insert(suggestions[Math.min(highlight, suggestions.length - 1)]!);
      return;
    }
    if (event.key === "Escape") {
      event.preventDefault();
      if (open) setClosed(true);
      else {
        onCancel();
        input.current?.blur();
      }
      return;
    }
    if (event.key === "Enter" || event.key === "Tab") {
      event.preventDefault();
      const move: CommitMove =
        event.key === "Enter"
          ? event.shiftKey
            ? "up"
            : "down"
          : event.shiftKey
            ? "left"
            : "right";
      onCommit(move);
    }
  };

  return (
    <div className="flex items-center gap-2" data-formula-bar="">
      <output
        aria-label={fm(sm.nameBox)}
        className="flex h-8 w-24 flex-none items-center justify-center rounded-sm border border-border bg-surface text-sm font-bold"
      >
        {address}
      </output>
      <span aria-hidden="true" className="w-6 text-center text-sm font-bold text-fg-muted italic">
        {PUNCT.fx}
      </span>
      <div className="relative flex-1">
        <input
          ref={input}
          role="combobox"
          aria-label={fm(sm.formula)}
          aria-expanded={open}
          aria-controls={open ? listId : undefined}
          aria-autocomplete="list"
          aria-activedescendant={open ? `${listId}-${highlight}` : undefined}
          aria-describedby={doc ? hintId : undefined}
          readOnly={readOnly}
          spellCheck={false}
          value={value}
          className="h-8 w-full rounded-sm border border-border bg-surface px-2 font-mono text-sm focus:border-border-focus focus:outline-2 focus:outline-border-focus"
          onFocus={() => {
            if (!readOnly) onStart();
          }}
          onChange={(event) => {
            setClosed(false);
            setHighlight(0);
            setCaret(event.target.selectionStart);
            onChange(event.target.value);
          }}
          onSelect={(event) => setCaret(event.currentTarget.selectionStart)}
          onKeyDown={onKeyDown}
        />
        {open ? (
          <ul
            id={listId}
            role="listbox"
            aria-label={fm(sm.functions)}
            className="absolute top-full left-0 z-40 mt-1 w-96 rounded-sm border border-border-strong bg-surface py-1 shadow-lg"
          >
            {suggestions.map((s, i) => (
              <li
                key={s.name}
                id={`${listId}-${i}`}
                role="option"
                aria-selected={i === highlight}
                className={`flex cursor-pointer gap-3 px-3 py-1.5 text-sm ${i === highlight ? "bg-surface-accent-subtle" : ""}`}
                onMouseDown={(event) => {
                  event.preventDefault();
                  insert(s);
                }}
              >
                <span className="w-20 flex-none font-mono font-bold">{s.name}</span>
                <span className="text-fg-muted">{fm(s.description)}</span>
              </li>
            ))}
            <li role="presentation" className="px-3 pt-1 text-xs text-fg-muted">
              {fm(sm.suggestionsHelp)}
            </li>
          </ul>
        ) : null}
        {doc && !open ? (
          <div
            id={hintId}
            className="absolute top-full left-0 z-40 mt-1 max-w-xl rounded-sm bg-surface-inverse px-3 py-2 text-sm text-fg-inverse shadow-lg"
            data-argument-hint=""
          >
            <Signature doc={doc} arg={context.call?.arg ?? 0} />
            {current ? (
              <p className="mt-1 text-xs text-fg-inverse-muted">
                {fm(sm.argumentHint, { name: fm(current.name), about: fm(current.about) })}
              </p>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}
