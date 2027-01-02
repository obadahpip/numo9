"use client";

import { IconSwap } from "@numo9/ui/craft";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";

import { useFormatMessage } from "@/i18n";

import { handOverEmail } from "../funnel/trialEmail";
import { ButtonLink } from "../button";
import { startMessages as m } from "./startMessages";

const ICON = {
  width: 22,
  height: 22,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2.2,
  strokeLinecap: "round",
  strokeLinejoin: "round",
} as const;

/**
 * The two ways in (Q-01-T09, Z-03). "Start free trial" is a link to the sign-up that grows into
 * the first field of it: pressing it asks for the email right there, and the same button (or the
 * arrow, or Enter) goes on. Nothing is sent or stored here.
 */
export function StartTrial({ trialHref, demoHref }: { trialHref: string; demoHref: string }) {
  const fm = useFormatMessage();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const email = useRef<HTMLInputElement>(null);
  const start = useRef<HTMLAnchorElement>(null);
  const id = useId();

  const go = () => {
    handOverEmail(email.current?.value ?? "");
    setLeaving(true);
    router.push(trialHref);
  };
  const onStart = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (open) {
      go();
      return;
    }
    setOpen(true);
    requestAnimationFrame(() => email.current?.focus({ preventScroll: true }));
  };
  const onKey = (event: KeyboardEvent) => {
    if (event.key !== "Escape" || !open) return;
    setOpen(false);
    start.current?.focus();
  };

  return (
    <div className="n9-trial" data-open={open ? "true" : "false"}>
      <form
        noValidate
        className="n9-trial-button n9-press"
        onSubmit={(event) => {
          event.preventDefault();
          go();
        }}
        onKeyDown={onKey}
      >
        <Link
          ref={start}
          href={trialHref}
          data-cta="home_hero_trial"
          aria-expanded={open}
          onClick={onStart}
          className="n9-trial-label"
        >
          {fm(m.startTrial)}
        </Link>
        <span className="n9-trial-field">
          <label htmlFor={`${id}-email`} className="sr-only">
            {fm(m.workEmail)}
          </label>
          <input
            ref={email}
            id={`${id}-email`}
            type="email"
            inputMode="email"
            autoComplete="email"
            spellCheck={false}
            placeholder={fm(m.workEmail)}
          />
          <button
            type="submit"
            aria-label={fm(m.trialGo)}
            className="n9-press grid size-11 shrink-0 place-items-center rounded-[11px] bg-web-sun text-web-text-on-sun hover:bg-web-sun-hover focus-visible:outline-web-paper"
          >
            <IconSwap
              on={leaving}
              from={
                <svg {...ICON}>
                  <path d="M5 12h14M13 6l6 6-6 6" />
                </svg>
              }
              to={
                <svg {...ICON}>
                  <path d="M5 12.5l4.5 4.5L19 7.5" />
                </svg>
              }
            />
          </button>
        </span>
      </form>
      <ButtonLink href={demoHref} kind="secondary" cta="home_hero_demo" className="n9-trial-second">
        {fm(m.tryDemo)}
      </ButtonLink>
    </div>
  );
}
