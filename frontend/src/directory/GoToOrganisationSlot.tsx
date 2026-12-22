"use client";

import { SearchIcon } from "@numo9/ui";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";
import { actingPractice, directoryPractice, loadMyOrganisations } from "@/org/myOrganisations";
import { GO_SEQUENCE_MS, PRACTICE_GO_KEYS } from "@/search/practicePages";
import { anotherDialogOpen, isTypingTarget } from "@/search/shortcuts";

import { GoToOrganisation } from "./GoToOrganisation";
import { m } from "./messages";

/**
 * Top bar search slot (V-01-T13): the "Go to organisation… Ctrl+K" button and its dialog, on
 * every page. The practice searched is the page's practice (`/p/:practice/…`), else the practice
 * the user acts through in the open organisation, else their first practice; a user with no
 * practice (an owner managing their own books) gets neither.
 */
export function GoToOrganisationSlot({ practice, org }: { practice?: string; org?: string }) {
  const t = useFormatMessage();
  const router = useRouter();
  const [found, setFound] = useState<string | undefined>(practice);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (practice) {
      setFound(practice);
      return;
    }
    let cancelled = false;
    loadMyOrganisations()
      .then((orgs) => {
        if (cancelled) return;
        const active = org ? orgs.find((item) => item.id === org) : undefined;
        setFound((active && actingPractice(active)?.practice_id) || directoryPractice(orgs));
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [practice, org]);

  // `g` then a letter opens a practice page (O-02-T17: `g e` → engagements) — on practice pages
  // only, never while typing, with a modifier or with a dialog open.
  useEffect(() => {
    if (!practice) return;
    let pressed: number | null = null;
    const onKey = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented) return;
      if (isTypingTarget(event.target) || anotherDialogOpen()) return;
      const now = Date.now();
      const go =
        pressed !== null && now - pressed <= GO_SEQUENCE_MS
          ? PRACTICE_GO_KEYS[event.key]
          : undefined;
      if (go) {
        event.preventDefault();
        pressed = null;
        router.push(go(practice));
      } else pressed = event.key === "g" ? now : null;
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [practice, router]);

  if (!found) return null;
  return (
    <>
      <button
        type="button"
        aria-keyshortcuts="Control+K Meta+K"
        onClick={() => setOpen(true)}
        className="flex h-9 items-center gap-2 overflow-hidden rounded-md border border-border bg-surface-subtle px-3 text-start text-sm whitespace-nowrap text-fg-subtle transition-colors duration-[var(--n9-motion-duration-fast)] hover:border-border-strong hover:text-fg-muted w-60"
      >
        <SearchIcon />
        <span className="truncate">{t(m.gotoButton)}</span>
        <kbd className="ms-auto rounded border border-border bg-surface px-1.5 font-sans text-xs text-fg-subtle">
          {t(m.gotoKeys)}
        </kbd>
      </button>
      <GoToOrganisation
        practice={found}
        open={open}
        onOpenChange={setOpen}
        navigate={(href) => router.push(href)}
      />
    </>
  );
}
