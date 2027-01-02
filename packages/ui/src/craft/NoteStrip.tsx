"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";

import type { ShellLinkComponent } from "../shell/AppShell";
import { Rosette } from "./Rosette";
import type { Tone } from "./tones";

const DefaultLink: ShellLinkComponent = (props) => <a {...props} />;

export interface StripNote {
  key: string;
  tone: Tone;
  icon: ReactNode;
  title: string;
  /** What the note says while it is closed: one figure and a few words. */
  face: ReactNode;
  /** What slides out of it when it opens. */
  paper: ReactNode;
  /** The whole note leads here. A tap on a closed note opens it first; the next one follows. */
  href?: string;
}

export interface NoteStripProps {
  /** Accessible name of the strip, e.g. "Your five products", or the id of the heading over it. */
  label?: string;
  labelledBy?: string;
  notes: StripNote[];
  /** Key of the open note; `null`: all closed. */
  open: string | null;
  onOpenChange: (key: string | null) => void;
  /** The pointer or the focus reached a note: a good moment to load its paper. */
  onReach?: (key: string) => void;
  /**
   * `web`: the large notes of the website, where one is always open and the pointer resting on a
   * note, or the focus, is enough to open it. Their papers are pictures, so they stay silent.
   */
  size?: "app" | "web";
  linkComponent?: ShellLinkComponent;
  className?: string;
}

/** How long the pointer rests on a note before it opens (website): passing over opens nothing. */
const REST_MS = 110;

/**
 * The product notes (Z-03): one banknote per product, side by side. The note you press grows in
 * place — the others give way instead of being swapped out — and its paper slides up. Pressing it
 * again closes it. Below 1280 px the notes stack.
 */
export function NoteStrip({
  label,
  labelledBy,
  notes,
  open,
  onOpenChange,
  onReach,
  size = "app",
  linkComponent: Link = DefaultLink,
  className,
}: NoteStripProps) {
  const ids = useId();
  const openAtPress = useRef(false);
  const resting = useRef(0);
  useEffect(() => () => window.clearTimeout(resting.current), []);
  const web = size === "web";
  return (
    <section
      aria-label={label}
      aria-labelledby={labelledBy}
      data-note-strip=""
      data-size={size}
      className={`n9-strip ${className ?? ""}`}
    >
      {notes.map((note) => {
        const on = note.key === open;
        return (
          <article
            key={note.key}
            data-tone={note.tone}
            data-note={note.key}
            data-open={on ? "true" : "false"}
            aria-labelledby={`${ids}-${note.key}-title`}
            className="n9-strip-note"
            onPointerEnter={(event) => {
              onReach?.(note.key);
              if (!web || event.pointerType !== "mouse") return;
              window.clearTimeout(resting.current);
              resting.current = window.setTimeout(() => onOpenChange(note.key), REST_MS);
            }}
            onPointerLeave={() => window.clearTimeout(resting.current)}
            onFocus={() => {
              onReach?.(note.key);
              if (web && !on) onOpenChange(note.key);
            }}
          >
            <Rosette />
            {note.href ? (
              <Link
                href={note.href}
                className="n9-strip-hit"
                aria-labelledby={`${ids}-${note.key}-title`}
                aria-describedby={`${ids}-${note.key}-face`}
                onPointerDown={() => {
                  openAtPress.current = on;
                }}
                onClick={(event) => {
                  if (event.detail === 0 || openAtPress.current) return; // keyboard, or already open
                  event.preventDefault();
                  onOpenChange(note.key);
                }}
              />
            ) : (
              <button
                type="button"
                className="n9-strip-hit"
                aria-labelledby={`${ids}-${note.key}-title`}
                aria-describedby={`${ids}-${note.key}-face`}
                aria-expanded={on}
                aria-controls={`${ids}-${note.key}-paper`}
                onClick={() => onOpenChange(on && !web ? null : note.key)}
              />
            )}
            <h3 id={`${ids}-${note.key}-title`} className="n9-strip-head figure">
              {note.icon}
              {note.title}
            </h3>
            <div id={`${ids}-${note.key}-face`} className="n9-strip-face">
              {note.face}
            </div>
            <div
              id={`${ids}-${note.key}-paper`}
              aria-hidden={web || undefined}
              className="n9-strip-paper"
            >
              {note.paper}
            </div>
          </article>
        );
      })}
    </section>
  );
}
