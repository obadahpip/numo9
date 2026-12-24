"use client";

/**
 * Self-service navigation (M-06, wireframes m06-500 … 502): Home · Time off · Claims · Time ·
 * Profile — a bottom tab bar on phones (fixed, 48 px+ targets, the current tab marked with
 * `aria-current="page"` and a bar, never colour alone) and a row of tabs from `md`. A tab whose
 * section the organisation's package doesn't include, or that a terminated employee no longer
 * has, isn't shown (`sections` from `GET …/me`).
 */
import Link from "next/link";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import type { Section } from "./api";
import { snm } from "./messages";

export type MeTab = "home" | "leave" | "claims" | "timesheets" | "profile";

const TABS: { key: MeTab; path: string; label: MessageDescriptor; section?: Section }[] = [
  { key: "home", path: "me", label: snm.home },
  { key: "leave", path: "me/leave", label: snm.leave, section: "leave" },
  { key: "claims", path: "me/claims", label: snm.claims, section: "claims" },
  { key: "timesheets", path: "me/timesheets", label: snm.timesheets, section: "timesheets" },
  { key: "profile", path: "me/profile", label: snm.profile, section: "profile" },
];

export function SelfServiceNav({
  org,
  current,
  sections,
}: Readonly<{ org: string; current: MeTab | null; sections?: Partial<Record<Section, boolean>> }>) {
  const fm = useFormatMessage();
  const shown = TABS.filter((tab) => !tab.section || sections?.[tab.section] !== false);
  return (
    <nav
      aria-label={fm(snm.nav)}
      data-me-nav=""
      // One navigation: these tabs on phones and tablets, the sidebar's My workspace section on
      // desktop (where the sidebar is always there) — never both with different names.
      className="fixed inset-x-0 bottom-0 z-20 border-t border-border bg-surface md:static md:mb-4 md:border-t-0 md:border-b lg:hidden"
    >
      <ul className="mx-auto flex max-w-3xl">
        {shown.map((tab) => {
          const active = tab.key === current;
          return (
            <li key={tab.key} className="flex-1">
              <Link
                href={`/o/${org}/${tab.path}`}
                aria-current={active ? "page" : undefined}
                data-tab={tab.key}
                className={`flex min-h-12 flex-col items-center justify-center border-t-4 px-1 text-xs md:border-t-0 md:border-b-4 md:text-sm ${
                  active
                    ? "border-fg font-semibold text-fg"
                    : "border-transparent text-fg-muted hover:text-fg"
                }`}
              >
                {fm(tab.label)}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
